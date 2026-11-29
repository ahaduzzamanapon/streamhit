using System;
using System.IO;
using System.Linq;
using System.Windows;

namespace NxlyDesktop
{
    public static class Program
    {
        [STAThread]
        public static void Main(string[] args)
        {
            string exeDir = AppDomain.CurrentDomain.BaseDirectory;
            if (!string.IsNullOrEmpty(exeDir))
            {
                Environment.CurrentDirectory = exeDir;
            }

            try
            {
                bool smokeTest = args != null && args.Any(a => a.Equals("--smoke-test", StringComparison.OrdinalIgnoreCase));
                var app = new Application();
                var win = new MainWindow(smokeTest);
                app.Run(win);
            }
            catch (Exception ex)
            {
                try { File.WriteAllText(Path.Combine(exeDir ?? ".", "crash.log"), ex.ToString()); } catch { }
                Console.Error.WriteLine(ex.ToString());
                Environment.Exit(1);
            }
        }
    }
}
