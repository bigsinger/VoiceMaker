using System;
using System.Text;
using System.Windows.Forms;
using System.IO;
class SelectFolder {
 [STAThread] static int Main(string[] args){
   Application.EnableVisualStyles();
   using(var dialog=new FolderBrowserDialog()){
    dialog.Description="选择本机生成目录。每次合成会单独创建一个作品文件夹。";
    dialog.ShowNewFolderButton=true;
    if(args.Length>0 && Directory.Exists(args[0])) dialog.SelectedPath=args[0];
    if(dialog.ShowDialog()==DialogResult.OK){
     var b=new UTF8Encoding(false).GetBytes(dialog.SelectedPath);
     using(var o=Console.OpenStandardOutput()){o.Write(b,0,b.Length);o.Flush();}
    }
   }
   return 0;
 }
}