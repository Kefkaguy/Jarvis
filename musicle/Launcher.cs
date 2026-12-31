using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
class Musicle {
    [STAThread]
    static void Main(string[] args) {
        var home = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        var root = AppDomain.CurrentDomain.BaseDirectory;
        var runtime = Path.Combine(home, @"DJKefka\venv\Scripts\pythonw.exe");
        try {
            var start = new ProcessStartInfo(runtime, @"-B -X utf8 musicle\runtime\desktop.py" + (Array.IndexOf(args, "--startup") >= 0 ? " --startup" : Array.IndexOf(args, "--quit") >= 0 ? " --quit" : ""));
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            using (var app = Process.Start(start)) {
                if (app.WaitForExit(5500) && app.ExitCode != 0) {
                    MessageBox.Show(@"Check %LOCALAPPDATA%\DJKefka\dj-api\desktop.log.", "Musicle startup failed");
                }
            }
        } catch(Exception ex) { MessageBox.Show(ex.Message,"Musicle"); }
    }
}
