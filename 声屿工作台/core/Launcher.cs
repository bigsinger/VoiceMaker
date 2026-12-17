using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
class Launch {
 [STAThread] static int Main(string[] args) {
  string root=AppDomain.CurrentDomain.BaseDirectory;
  try {
   var pi=new ProcessStartInfo(Path.Combine(root,@"runtime\pythonw.exe"),@"-B core\start.py"+(args.Length==1 && args[0]=="--headless"?" --headless":""));
   pi.WorkingDirectory=root;pi.UseShellExecute=false;pi.CreateNoWindow=true;
   if(!File.Exists(Path.Combine(root,"工作台.html"))) throw new IOException("请先完整解压文件夹。");
   Process.Start(pi);return 0;
  }catch(Exception ex) {MessageBox.Show(ex.Message,"声屿");return 1;}
 }
}