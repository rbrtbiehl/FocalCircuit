// Exercise the real dialog on a Windows runner without downloading or
// installing Python. Only the location of the interpreter changes on retry.
using System;
using System.IO;
using System.Linq;
using System.Windows.Forms;

class SetupTests
{
    [STAThread]
    static int Main(string[] args)
    {
        string app = Path.GetFullPath(args[0]);
        Environment.SetEnvironmentVariable("FC_PYTHON", Path.Combine(app, "missing python.exe"));
        Application.EnableVisualStyles();
        using (var form = new Setup(app))
        using (var timer = new Timer { Interval = 200 })
        {
            bool retried = false;
            var buttons = form.Controls.OfType<Button>();
            // Follow the same primary action as its label changes. The
            // download button appears before it in the tab order.
            var action = buttons.Single(button => button.Text == "Accept and install");
            form.Shown += delegate {
                action.PerformClick();
                timer.Start();
            };
            timer.Tick += delegate {
                if (!action.Enabled) return;
                if (retried || action.Text != "Check again" ||
                    !buttons.Any(button => button.Visible && button.Text.Contains("Python")) ||
                    Directory.Exists(Path.Combine(app, ".venv")))
                {
                    Console.Error.WriteLine("Unexpected installer state. Action = {0}, already retried = {1}", action.Text, retried);
                    Console.Error.WriteLine(File.ReadAllText(Path.Combine(app, "setup.log")));
                    form.DialogResult = DialogResult.Cancel;
                    return;
                }
                Console.WriteLine("Missing Python detected before creating a virtual environment. Retrying.");
                retried = true;
                Environment.SetEnvironmentVariable("FC_PYTHON", null);
                action.PerformClick();
            };
            return form.ShowDialog() == DialogResult.OK && retried &&
                File.Exists(Path.Combine(app, @".venv\Scripts\pythonw.exe")) ? 0 : 1;
        }
    }
}
