using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class MingleWindow : Form {
    private readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    private readonly WebView2 view = new WebView2();
    private readonly Label status = new Label();
    private Process backend;
    private string ready;
    private bool closing;
    private IntPtr job;
    [DllImport("kernel32.dll")] private static extern IntPtr CreateJobObject(IntPtr attrs, string name);
    [DllImport("kernel32.dll")] private static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll")] private static extern bool SetInformationJobObject(IntPtr job, int type, IntPtr data, uint size);
    [DllImport("kernel32.dll")] private static extern bool CloseHandle(IntPtr handle);


    [DllImport("user32.dll")] private static extern bool ReleaseCapture();
    [DllImport("user32.dll")] private static extern IntPtr SendMessage(IntPtr hwnd,int msg,IntPtr w,IntPtr l);
    private const int Grip = 6;

    private void ToggleMaximize() {
        MaximizedBounds = Screen.FromHandle(Handle).WorkingArea;
        WindowState = WindowState == FormWindowState.Maximized ? FormWindowState.Normal : FormWindowState.Maximized;
    }
    private void SyncWindowState() {
        if(view.CoreWebView2!=null && !closing)
            view.CoreWebView2.PostWebMessageAsString(WindowState==FormWindowState.Maximized?"maximized":"normal");
    }
    private void UpdateFrame() {
        if(WindowState==FormWindowState.Minimized)return;
        bool full=WindowState==FormWindowState.Maximized;
        SyncWindowState();
        Padding=new Padding(full?0:Grip,full?0:Grip,full?0:Grip,full?0:Grip);
        var previous=Region;
        if(full)Region=null;
        else {using(var path=new System.Drawing.Drawing2D.GraphicsPath()){
            int d=32;path.AddArc(0,0,d,d,180,90);path.AddArc(Width-d,0,d,d,270,90);
            path.AddArc(Width-d,Height-d,d,d,0,90);path.AddArc(0,Height-d,d,d,90,90);path.CloseFigure();Region=new System.Drawing.Region(path);
        }}
        if(previous!=null)previous.Dispose();
    }
    protected override void WndProc(ref Message msg) {
        base.WndProc(ref msg);
        if(msg.Msg!=0x84 || WindowState!=FormWindowState.Normal)return;
        int xy=unchecked((int)msg.LParam.ToInt64());var pt=PointToClient(new System.Drawing.Point((short)xy,(short)(xy>>16)));
        bool left=pt.X<Grip,right=pt.X>=ClientSize.Width-Grip,top=pt.Y<Grip,bottom=pt.Y>=ClientSize.Height-Grip;
        int hit=top?(left?13:right?14:12):bottom?(left?16:right?17:15):left?10:right?11:0;
        if(hit!=0)msg.Result=new IntPtr(hit);
    }
    private MingleWindow() {
        Icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        FormBorderStyle=FormBorderStyle.None;BackColor=System.Drawing.Color.FromArgb(24,24,27);
        Text = "Mingle · 高光提取"; Width = 1370; Height = 900;
        MinimumSize = new System.Drawing.Size(900,650); StartPosition=FormStartPosition.CenterScreen;
        status.Dock=DockStyle.Fill;status.TextAlign=System.Drawing.ContentAlignment.MiddleCenter;status.Text="正在启动 Mingle…";
        view.Dock=DockStyle.Fill;Controls.Add(view);Controls.Add(status);status.BringToFront();status.ForeColor=System.Drawing.Color.White;
        Resize+=delegate{UpdateFrame();};UpdateFrame();
        Shown += async delegate { await StartClient(); };
        FormClosed += delegate { closing=true;if(backend!=null && !backend.HasExited)backend.Kill();if(job!=IntPtr.Zero)CloseHandle(job);if(ready!=null && File.Exists(ready))File.Delete(ready); };
    }
    private async Task StartClient() {
        try {
            string data=Path.Combine(root,".local");Directory.CreateDirectory(data);
            ready=Path.Combine(data,"desktop-port-"+Guid.NewGuid().ToString("N")+".txt");
            string python=Path.Combine(root,@"runtime\pythonw.exe");
            if(!File.Exists(python)) python=Path.Combine(root,@".venv\Scripts\pythonw.exe");
            var start=new ProcessStartInfo(python, "-B -Es desktop.py \""+ready+"\"");
            start.EnvironmentVariables.Remove("DASHSCOPE_API_KEY");
            start.WorkingDirectory=root;start.UseShellExecute=false;start.CreateNoWindow=true;
            backend=Process.Start(start);
            // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE also cleans up FFmpeg children on exit.
            job=CreateJobObject(IntPtr.Zero,null);int size=144;IntPtr info=Marshal.AllocHGlobal(size);
            try { Marshal.Copy(new byte[size],0,info,size);Marshal.WriteInt32(info,16,0x2000);
                  if(SetInformationJobObject(job,9,info,(uint)size))AssignProcessToJobObject(job,backend.Handle); }
            finally {Marshal.FreeHGlobal(info);}
            for(int i=0;i<600 && !File.Exists(ready);i++) {
                if(closing)return;if(backend.HasExited)throw new Exception("本地服务未能启动，请查看 logs/desktop.log。");await Task.Delay(100);
            }
            if(closing)return;
            // 就绪文件是「端口\n令牌」两行；只取端口行拼 origin（旧版 ReadAllText 会把令牌行并进去导致无效 URI）。
            string portLine="",tokenLine="";
            foreach(string line in File.ReadAllLines(ready)) { string t=line.Trim(); if(t.Length>0 && portLine.Length==0) portLine=t; else if(t.Length>0 && tokenLine.Length==0) tokenLine=t; }
            File.Delete(ready);
            var origin=new Uri("http://127.0.0.1:"+portLine);
            var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(data,"webview-profile"));
            await view.EnsureCoreWebView2Async(env);
            view.CoreWebView2.Settings.IsPasswordAutosaveEnabled=false;
            view.CoreWebView2.Settings.IsGeneralAutofillEnabled=false;
            view.CoreWebView2.NavigationStarting += (sender,e)=>{Uri u;if(!Uri.TryCreate(e.Uri,UriKind.Absolute,out u)||u.GetLeftPart(UriPartial.Authority)!=origin.GetLeftPart(UriPartial.Authority))e.Cancel=true;};
            view.CoreWebView2.NewWindowRequested += (sender,e)=>{e.Handled=true;};
            view.CoreWebView2.NavigationCompleted += (sender,e)=>{if(e.IsSuccess){status.Visible=false;view.Focus();}else{status.Text="页面加载失败："+e.WebErrorStatus;}};
            await view.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(
                "document.addEventListener('DOMContentLoaded',()=>{const style=document.createElement('style');style.textContent='body:has(.client-window){margin:0;background:#18181b}.client-window{width:100%!important;height:100%!important;min-height:0!important;max-width:none!important;max-height:none!important;padding:0!important;border-radius:0!important;box-shadow:none!important}#client-inner{border-radius:12px}';document.head.append(style)},{once:true})");
            view.CoreWebView2.WebMessageReceived += (sender,e)=>{
                Uri source;
                if(!Uri.TryCreate(e.Source,UriKind.Absolute,out source)||source.GetLeftPart(UriPartial.Authority)!=origin.GetLeftPart(UriPartial.Authority))return;
                string msg;
                try{msg=e.TryGetWebMessageAsString();}catch(ArgumentException){return;}
                string[] p=msg.Split('|');
                switch(p[0]){
                    case "minimize": WindowState=FormWindowState.Minimized;break;
                    case "maximize": ToggleMaximize();break;
                    case "close": BeginInvoke(new Action(Close));break;
                    case "drag": ReleaseCapture();SendMessage(Handle,0xA1,new IntPtr(2),IntPtr.Zero);break;
                    case "sync": SyncWindowState();break;
                    // 桌面宿主通道，协议见 rebuild/native-bridge.js：
                    //   save-as|req|title|filter|filename（除 req 外一律 encodeURIComponent）
                    //   reveal|path
                    //   select-folder|req|title
                    // 回包统一 save-as-reply|req|路径（取消为空串）。
                    case "save-as": HandleSaveAs(p);break;
                    case "reveal": HandleReveal(p);break;
                    case "select-folder": HandleSelectFolder(p);break;
                }
            };
            await view.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(File.ReadAllText(Path.Combine(root,@"rebuild\window-controls.js")));
            string revision = File.GetLastWriteTimeUtc(Path.Combine(root,@"rebuild\mingle.html")).Ticks.ToString();
            view.CoreWebView2.Navigate(new Uri(origin,"/mingle?ui="+revision+(tokenLine.Length>0?"#token="+Uri.EscapeDataString(tokenLine):"")).AbsoluteUri);
        } catch(WebView2RuntimeNotFoundException){
            if(!closing){MessageBox.Show("请安装 Microsoft Edge WebView2 Runtime 后重试。", "Mingle · 缺少组件");Close();}
        } catch(Exception e){if(!closing){MessageBox.Show(e.Message,"Mingle 启动失败");Close();}}
    }
    private void Reply(string req,string path) {
        if(view.CoreWebView2!=null)view.CoreWebView2.PostWebMessageAsString("save-as-reply|"+req+"|"+path);
    }
    private void HandleSaveAs(string[] p) {
        if(p.Length<5)return;
        string req=p[1],title=Uri.UnescapeDataString(p[2]),filter=Uri.UnescapeDataString(p[3]),filename=Uri.UnescapeDataString(p[4]);
        string path="";
        try {
            using(var dlg=new SaveFileDialog()) {
                dlg.Title=title;dlg.Filter=filter;dlg.FileName=filename;
                if(dlg.ShowDialog(this)==DialogResult.OK)path=dlg.FileName;
            }
        } catch(Exception){path="";}
        Reply(req,path);
    }
    private void HandleReveal(string[] p) {
        if(p.Length<2)return;string path=p[1];
        try {
            if(File.Exists(path))Process.Start("explorer.exe","/select,\""+path+"\"");
            else if(Directory.Exists(path))Process.Start("explorer.exe","\""+path+"\"");
        } catch(Exception){}
    }
    private void HandleSelectFolder(string[] p) {
        if(p.Length<3)return;
        string req=p[1],title=Uri.UnescapeDataString(p[2]);string path="";
        try {
            using(var dlg=new FolderBrowserDialog()) {
                dlg.Description=title;dlg.ShowNewFolderButton=true;
                if(dlg.ShowDialog(this)==DialogResult.OK)path=dlg.SelectedPath;
            }
        } catch(Exception){path="";}
        Reply(req,path);
    }
    [STAThread] static void Main() {
        bool first;using(var mutex=new Mutex(true,"Local\\MingleDesktopApp",out first)) {
            if(!first){MessageBox.Show("Mingle 已经打开，请切换到现有窗口。","Mingle");return;}
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Application.Run(new MingleWindow());
        }
    }
}
