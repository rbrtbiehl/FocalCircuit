using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("FocalCircuit Windows Setup")]
[assembly: AssemblyProduct("FocalCircuit")]
[assembly: AssemblyDescription("FocalCircuit 0.6.1 Beta 6.1 Direct USB installer for Windows x64")]
[assembly: AssemblyVersion("0.6.1.601")]
[assembly: AssemblyFileVersion("0.6.1.601")]
[assembly: AssemblyInformationalVersion("0.6.1-beta.6.1")]

class Setup : Form
{
    const string Title = "FocalCircuit 0.6.1 Beta 6.1";
    const string Folder = "FocalCircuit-0.6.1-Beta6.1";
    const string Installer = "FocalCircuit-Setup-0.6.1-beta.6.1-x64.exe";
    const string Digest = "6b1904275b3d9066044618826b0956a298a693d0eace6c7d247dcbf566fe39f2";

    static void CheckPackage()
    {
        using (Stream data = Assembly.GetExecutingAssembly().GetManifestResourceStream("station.zip"))
        using (SHA256 sha = SHA256.Create())
        {
            string value = BitConverter.ToString(sha.ComputeHash(data)).Replace("-", "").ToLowerInvariant();
            if (value != Digest) throw new InvalidDataException("Embedded station archive checksum mismatch.");
            data.Position = 0;
            using (ZipArchive zip = new ZipArchive(data))
                foreach (string name in new [] {"Setup.cmd", "setup_runtime.py", "app.py", "camera_worker.py", "usb_driver.py", "usb_windows.py", "wireless.py", "SOFTWARE-TERMS.md", "THIRD-PARTY.md", "TESTER.md"})
                    if (zip.GetEntry(Folder + "/" + name) == null)
                        throw new InvalidDataException("Missing " + name);
        }
    }

    // Reuse the same extracted directory for retries. Never ask the user to
    // find a temporary folder or re-run the installer after installing Python.
    static int Install(string app, Action<string> report)
    {
        var command = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"),
                                           "/d /c Setup.cmd --ci 2>&1");
        command.WorkingDirectory = app;
        command.UseShellExecute = false;
        command.CreateNoWindow = true;
        command.RedirectStandardOutput = true;
        command.StandardOutputEncoding = Encoding.UTF8;
        using (var log = new StreamWriter(Path.Combine(app, "setup.log"), true))
        using (Process setup = Process.Start(command))
        {
            log.AutoFlush = true;
            log.WriteLine(DateTime.Now.ToString("s"));
            string line;
            while ((line = setup.StandardOutput.ReadLine()) != null)
            {
                log.WriteLine(line);
                report(line);
            }
            setup.WaitForExit();
            return setup.ExitCode;
        }
    }

    readonly Label heading = new Label();
    readonly Label info = new Label();
    readonly TextBox details = new TextBox();
    readonly LinkLabel files = new LinkLabel();
    readonly Button help = new Button();
    readonly Button next = new Button();
    readonly Button cancel = new Button();
    readonly BackgroundWorker worker = new BackgroundWorker();
    string url;

    void Open(string target)
    {
        try { Process.Start(new ProcessStartInfo(target) { UseShellExecute = true }); }
        catch (Exception error) { MessageBox.Show(error.Message + "\n\n" + target, Title); }
    }

    internal Setup(string app)
    {
        Text = Title + " Setup";
        Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location);
        StartPosition = FormStartPosition.CenterScreen;
        Font = new Font("Segoe UI", 10);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96, 96);
        ClientSize = new Size(640, 460);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        heading.SetBounds(22, 16, 596, 36);
        heading.Font = new Font(Font.FontFamily, 15, FontStyle.Bold);
        heading.Text = "Install " + Title;
        info.SetBounds(24, 60, 592, 86);
        info.Text = "Close any running station. Setup checks Python and Windows, then downloads libraries from PyPI and a portrait model from Google. Review the terms below and the third-party notices in the setup folder. Choose Accept and install to agree to the terms.";
        details.SetBounds(24, 148, 592, 198);
        details.Multiline = true;
        details.ReadOnly = true;
        details.ScrollBars = ScrollBars.Vertical;
        details.Text = File.ReadAllText(Path.Combine(app, "SOFTWARE-TERMS.md")).Replace("\r\n", "\n").Replace("\n", "\r\n");
        files.SetBounds(24, 356, 590, 26);
        files.Text = "Open setup folder for third-party notices and logs";
        files.LinkClicked += delegate { Open(app); };
        help.SetBounds(24, 397, 265, 40);
        help.Visible = false;
        help.Click += delegate { Open(url); };
        next.SetBounds(304, 397, 192, 40);
        next.Text = "Accept and install";
        next.Click += delegate {
            next.Enabled = false;
            cancel.Enabled = false;
            help.Visible = false;
            details.Clear();
            heading.Text = "Checking this computer";
            info.Text = "Keep setup open while it checks requirements and tests the station. Downloads can take several minutes.";
            worker.RunWorkerAsync();
        };
        cancel.SetBounds(506, 397, 110, 40);
        cancel.Text = "Cancel";
        cancel.DialogResult = DialogResult.Cancel;
        CancelButton = cancel;
        Controls.AddRange(new Control[] { heading, info, details, files, help, next, cancel });
        FormClosing += delegate(object sender, FormClosingEventArgs e) {
            if (worker.IsBusy && e.CloseReason == CloseReason.UserClosing) e.Cancel = true;
        };

        worker.WorkerReportsProgress = true;
        worker.DoWork += delegate(object sender, DoWorkEventArgs e) {
            e.Result = Install(app, line => worker.ReportProgress(0, line));
        };
        worker.ProgressChanged += delegate(object sender, ProgressChangedEventArgs e) {
            string line = (string)e.UserState;
            if (line.StartsWith("[") && line.Contains("/7]"))
                heading.Text = line.Substring(0, 5) + " Installing FocalCircuit";
            details.AppendText(line + Environment.NewLine);
        };
        worker.RunWorkerCompleted += delegate(object sender, RunWorkerCompletedEventArgs e) {
            if (e.Error != null) details.AppendText(e.Error.Message + Environment.NewLine);
            int result = e.Error == null ? (int)e.Result : -1;
            if (result == 0) { DialogResult = DialogResult.OK; return; }
            next.Enabled = true;
            cancel.Enabled = true;
            ShowProblem(result);
        };
    }

    void ShowProblem(int code)
    {
        next.Text = "Check again";
        url = null;
        switch (code)
        {
            case 10:
                heading.Text = "Python is needed";
                info.Text = "No usable 64-bit Python 3.12, 3.13 or 3.14 was found. Download the Windows x64 installer from Python.org, run it and choose Install Now with pip. Leave this window open. When Python finishes, click Check again to continue.";
                help.Text = "Download Python 3.14 x64";
                url = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe";
                break;
            case 11:
                heading.Text = "Windows media components are missing";
                info.Text = "On Windows N or KN, install the Media Feature Pack from Optional features. Restart Windows and reopen FocalCircuit setup if required. On other editions check Windows Media Foundation with your administrator.";
                help.Text = "Microsoft media instructions";
                url = "https://support.microsoft.com/en-us/windows/experience/platform-variants/media-feature-pack-for-windows-n";
                break;
            case 12:
                heading.Text = "Check the Visual C++ runtime";
                info.Text = "The station test failed and Windows could not load a runtime library. Download and run Microsoft's Visual C++ x64 installer, choose Install or Repair, then click Check again.";
                help.Text = "Download Microsoft runtime";
                url = "https://aka.ms/vc14/vc_redist.x64.exe";
                break;
            default:
                heading.Text = "Setup needs attention";
                next.Text = "Retry";
                if (code == 20) info.Text = "Could not create the private Python environment. Check free space, folder permissions and Python's pip installation.";
                else if (code == 21) info.Text = "Library installation failed. Check disk space and access to PyPI and files.pythonhosted.org.";
                else if (code == 22) info.Text = "The portrait model failed to download or verify. Check access to storage.googleapis.com.";
                else info.Text = "The station did not pass setup. Review the messages below.";
                info.Text += " See setup.log in the setup folder for details. Correct the issue and click Retry.";
                break;
        }
        help.Visible = url != null;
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
            CheckPackage();
            Directory.CreateDirectory(root);
            using (Stream data = Assembly.GetExecutingAssembly().GetManifestResourceStream("station.zip"))
            using (ZipArchive archive = new ZipArchive(data))
                archive.ExtractToDirectory(root);
            if (test)
            {
                int result = Install(app, Console.WriteLine);
                if (result != 0) return result;
            }
            else
            {
                Application.EnableVisualStyles();
                using (var form = new Setup(app))
                    if (form.ShowDialog() != DialogResult.OK) return 1;
            }
            string desktop = test ? root : Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string link = Path.Combine(desktop, Title + ".lnk");
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic shortcut = shell.CreateShortcut(link);
            shortcut.TargetPath = Path.Combine(app, @".venv\Scripts\pythonw.exe");
            shortcut.Arguments = "\"" + Path.Combine(app, "app.py") + "\"";
            shortcut.WorkingDirectory = app;
            shortcut.IconLocation = Path.Combine(app, Installer) + ",0";
            File.Copy(Assembly.GetExecutingAssembly().Location, Path.Combine(app, Installer));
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
