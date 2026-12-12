using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

[assembly: AssemblyTitle("FocalCircuit Windows Setup")]
[assembly: AssemblyProduct("FocalCircuit")]
[assembly: AssemblyDescription("FocalCircuit 0.6.1 Beta 3 Direct USB installer for Windows x64")]
[assembly: AssemblyVersion("0.6.1.3")]
[assembly: AssemblyFileVersion("0.6.1.3")]
[assembly: AssemblyInformationalVersion("0.6.1-beta.3")]

class Setup
{
    const string Title = "FocalCircuit 0.6.1 Beta 3";
    const string Folder = "FocalCircuit-0.6.1-Beta3";

    const string Digest = "a2879dd7449049741f19b4ae649bad19c9f3ab5352d507d34b93670ea7df3fce";

    static void CheckPackage()
    {
        using (Stream data = Assembly.GetExecutingAssembly().GetManifestResourceStream("station.zip"))
        using (SHA256 sha = SHA256.Create())
        {
            string value = BitConverter.ToString(sha.ComputeHash(data)).Replace("-", "").ToLowerInvariant();
            if (value != Digest) throw new InvalidDataException("Embedded station archive checksum mismatch.");
            data.Position = 0;
            using (ZipArchive zip = new ZipArchive(data))
                foreach (string name in new [] {"Setup.cmd", "app.py", "camera_worker.py", "usb_driver.py", "wireless.py", "SOFTWARE-TERMS.md", "THIRD-PARTY.md", "TESTER.md"})
                    if (zip.GetEntry(Folder + "/" + name) == null)
                        throw new InvalidDataException("Missing " + name);
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--verify-package")
        {
            CheckPackage();
            return 0;
        }
        bool test = args.Length == 1 && args[0] == "--test-install";
        string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                   "FocalCircuit", "Versions", Guid.NewGuid().ToString("N"));
        string app = Path.Combine(root, Folder);
        try
        {
            if (!test && MessageBox.Show(
                "Install the FocalCircuit USB beta in a separate folder for this user? Close any running station first.\n\n" +
                "Requires Python 3.12 x64 with the Windows launcher. Setup downloads packages from PyPI " +
                "and a portrait model from Google. Keep the setup window open until testing finishes.",
                Title, MessageBoxButtons.OKCancel) != DialogResult.OK) return 1;

            CheckPackage();
            Directory.CreateDirectory(root);
            using (Stream data = Assembly.GetExecutingAssembly().GetManifestResourceStream("station.zip"))
            using (ZipArchive archive = new ZipArchive(data))
                archive.ExtractToDirectory(root);

            if (!test)
            {
                Process.Start(app);
                if (MessageBox.Show("Review SOFTWARE-TERMS.md and THIRD-PARTY.md in the opened folder. " +
                    "Accept the FocalCircuit software terms and continue with installation?", Title, MessageBoxButtons.OKCancel) != DialogResult.OK)
                    return 1;
            }

            var command = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"),
                                               "/d /c Setup.cmd --ci");
            command.WorkingDirectory = app;
            command.UseShellExecute = false;
            using (Process setup = Process.Start(command))
            {
                setup.WaitForExit();
                if (setup.ExitCode != 0)
                    throw new Exception("Setup failed. Check Python 3.12 x64 and internet access. " +
                        "Run Setup.cmd in the extracted folder to see details.\n" + app);
            }

            string desktop = test ? root : Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string link = Path.Combine(desktop, Title + ".lnk");
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic shortcut = shell.CreateShortcut(link);
            shortcut.TargetPath = Path.Combine(app, @".venv\Scripts\pythonw.exe");
            shortcut.Arguments = "\"" + Path.Combine(app, "app.py") + "\"";
            shortcut.WorkingDirectory = app;
            shortcut.IconLocation = Path.Combine(app, "Setup.exe") + ",0";
            File.Copy(Assembly.GetExecutingAssembly().Location, Path.Combine(app, "Setup.exe"));
            shortcut.Save();
            dynamic saved = shell.CreateShortcut(link);
            if (!File.Exists(link) || !File.Exists((string)saved.TargetPath))
                throw new Exception("Shortcut creation failed. Open FocalCircuit.cmd in " + app);
            if (!test && MessageBox.Show("Setup passed. Use the desktop shortcut for future launches. " +
                "Open FocalCircuit now?", Title, MessageBoxButtons.YesNo) == DialogResult.Yes)
                Process.Start(link);
            return 0;
        }
        catch (Exception error)
        {
            if (test) throw;
            MessageBox.Show(error.Message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
