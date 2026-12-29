using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using System.Collections.Generic;
using Microsoft.Win32;
class ProjectLauncher : Form {
#if FINLEDGER
 const string AppName="FinLedger OCR"; const int Port=8502; const string Entry="app/streamlit_app.py"; const string ImportCheck="import streamlit, pydantic, pypdf, openpyxl";
#else
 const string AppName="StudyCast AI"; const int Port=8501; const string Entry="app/main.py"; const string ImportCheck="import streamlit, pypdf, google.genai, edge_tts, dotenv";
#endif
 static readonly string Home=AppDomain.CurrentDomain.BaseDirectory;
 static readonly string Root=Directory.Exists(Path.Combine(Home,"Kaynak Kod"))?Path.Combine(Home,"Kaynak Kod"):Home;
 static readonly string Url="http://127.0.0.1:"+Port;
 Label state; Button open, setup, stop; bool active=false, closing=false, browserOpened=false; Child process; 
 static string Q(string s){return "\""+s.Replace("\"","\\\"")+"\"";}
 static string Venv(){return Path.Combine(Root,@".venv\Scripts\python.exe");}
 static bool OpenPort(){try{var x=new TcpListener(IPAddress.Loopback,Port);x.Start();x.Stop();return true;}catch{return false;}}
 static bool Health(){try{var req=(HttpWebRequest)WebRequest.Create(Url+"/_stcore/health");req.Timeout=1500;req.Proxy=null;using(var r=(HttpWebResponse)req.GetResponse()){using(var rd=new StreamReader(r.GetResponseStream()))return r.StatusCode==HttpStatusCode.OK&&rd.ReadToEnd().Trim()=="ok";}}catch{return false;}}
 static bool HomeOk(){try{var req=(HttpWebRequest)WebRequest.Create(Url+"/");req.Proxy=null;req.Timeout=2000;using(var r=(HttpWebResponse)req.GetResponse())return r.StatusCode==HttpStatusCode.OK;}catch{return false;}}
 static bool RunQuiet(string file,string args,int seconds){try{using(var child=new Child(file,args,Root,null)){return child.P.WaitForExit(seconds*1000)&&child.P.ExitCode==0;}}catch{return false;}}
 static bool Ready(){return File.Exists(Venv())&&RunQuiet(Venv(),"-c "+Q(ImportCheck),30);}
 static string FindPython(){
  var candidates=new List<string>(); foreach(string root in new[]{Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"Programs\Python"),Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Python"),Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles)})try{foreach(string d in Directory.GetDirectories(root,"Python*"))candidates.Add(Path.Combine(d,"python.exe"));}catch{}
  string path=Environment.GetEnvironmentVariable("PATH")??"";foreach(string d in path.Split(';'))try{if(!d.Contains("WindowsApps"))candidates.Add(Path.Combine(d,"python.exe"));}catch{}
  foreach(var hive in new[]{Registry.CurrentUser,Registry.LocalMachine})try{using(var core=hive.OpenSubKey(@"Software\Python\PythonCore"))if(core!=null)foreach(string name in core.GetSubKeyNames())using(var ip=core.OpenSubKey(name+"\\InstallPath"))if(ip!=null){string val=ip.GetValue("ExecutablePath") as string;if(!String.IsNullOrEmpty(val))candidates.Add(val);string dir=ip.GetValue(null) as string;if(!String.IsNullOrEmpty(dir))candidates.Add(Path.Combine(dir,"python.exe"));}}catch{}
  foreach(var f in candidates)if(File.Exists(f)&&RunQuiet(f,"-c "+Q("import sys; assert sys.version_info >= (3,11)"),8))return f;
  return null;
 }
 ProjectLauncher(){
  Text=AppName+" | Başlatıcı"; ClientSize=new Size(470,245); FormBorderStyle=FormBorderStyle.FixedDialog; MaximizeBox=false; StartPosition=FormStartPosition.CenterScreen; BackColor=Color.FromArgb(23,29,39); ForeColor=Color.White;
  var title=new Label{Text=AppName,Font=new Font("Segoe UI",23,FontStyle.Bold),AutoSize=true,Location=new Point(24,21)}; Controls.Add(title);
  state=new Label{Text="Hazırlanıyor...",Font=new Font("Segoe UI",11),Location=new Point(25,79),Size=new Size(425,86),ForeColor=Color.Gainsboro}; Controls.Add(state);
  open=Btn("Tarayıcıda aç",24); setup=Btn("Kurulumu hazırla",170); stop=Btn("Kapat",316);open.Enabled=false;setup.Enabled=false;
  open.Click+=(s,e)=>OpenBrowser();setup.Click+=(s,e)=>{if(MessageBox.Show("Gerekli ücretsiz Python paketleri çevrimiçi indirilecektir. Yerel dosyalarınız değiştirilmeyecek. Devam edilsin mi?",AppName,MessageBoxButtons.YesNo,MessageBoxIcon.Information)==DialogResult.Yes)BeginSetup();};stop.Click+=(s,e)=>Close();
  Shown+=(s,e)=>BeginStart(); FormClosing+=(s,e)=>{closing=true;if(process!=null)process.Dispose();};
 }
 Button Btn(string text,int x){var b=new Button{Text=text,Location=new Point(x,183),Size=new Size(135,37),FlatStyle=FlatStyle.Flat,ForeColor=Color.White,BackColor=Color.FromArgb(44,54,69),Font=new Font("Segoe UI",9)};Controls.Add(b);return b;}
 void Update(string txt,bool canOpen,bool canSetup){if(IsDisposed||closing)return;try{BeginInvoke((Action)delegate {state.Text=txt;open.Enabled=canOpen;setup.Enabled=canSetup;});}catch{}}
 void OpenBrowser(){try{Process.Start(new ProcessStartInfo(Url){UseShellExecute=true});browserOpened=true;}catch{state.Text="Tarayıcı açılamadı. Bu adresi tarayıcıya yapıştır: "+Url;}}
 void BeginSetup(){if(active)return;active=true;setup.Enabled=false;ThreadPool.QueueUserWorkItem(delegate{try{Update("Python kurulumu kontrol ediliyor...",false,false);if(!File.Exists(Venv())){var py=FindPython();if(py==null)throw new Exception("Python 3.11 veya 3.12 kurulu değil. python.org adresinden Python yükleyip tekrar deneyin.");Update("Sanal ortam hazırlanıyor...",false,false);using(var c=new Child(py,"-m venv "+Q(Path.Combine(Root,".venv")),Root,null)){if(!c.P.WaitForExit(60000)||c.P.ExitCode!=0)throw new Exception("Python ortamı oluşturulamadı.");}}
  Update("Gerekli paketler kuruluyor. İnternet hızına göre bekleyin...",false,false);using(var c=new Child(Venv(),"-m pip install --disable-pip-version-check -r requirements.txt",Root,null)){if(!c.P.WaitForExit(900000)||c.P.ExitCode!=0)throw new Exception("Paket kurulamadı. İnternet ve Python kurulumu kontrol edilmeli. "+c.LastError());}
  active=false;BeginStart();
 }catch(Exception ex){active=false;Update(ex.Message,false,true);}});}
 void BeginStart(){if(active||closing)return;active=true;ThreadPool.QueueUserWorkItem(delegate{try{
  if(!Ready()){active=false;Update("Python çalışma ortamı hazır değil. Kurulum için aşağıdaki düğmeyi kullanın.",false,true);return;}
  if(!OpenPort())throw new Exception(Port+" bağlantı noktası dolu. Diğer uygulamayı kontrol edin; hiçbir uygulama kapatılmadı.");
  Update("Uygulama başlatılıyor...",false,false);var p=CreateServer(false);process=p;
  if(!WaitServer(p,65))throw new Exception("Uygulama zamanında açılamadı. "+p.LastError());
  Update("Hazır! "+Url+"\nUygulama bu pencere açıkken çalışır.",true,false);if(!closing)BeginInvoke((Action)delegate{if(!browserOpened)OpenBrowser();});
  while(!closing&&!p.P.HasExited)Thread.Sleep(500);
  if(!closing){active=false;Update("Uygulama kapandı. Başlatıcıyı yeniden açın. "+p.LastError(),false,false);}
 }catch(Exception ex){if(process!=null)process.Dispose();process=null;active=false;Update(ex.Message,false,false);}});}
 static Child CreateServer(bool verify){var env=new Dictionary<string,string>();env["PYTHONPATH"]=Root;env["PYTHONUTF8"]="1";env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"]="false";
 if(verify){env["GEMINI_API_KEY"]="";
#if FINLEDGER
 string t=Path.Combine(Path.GetTempPath(),"FinLedger-LauncherCheck-"+Guid.NewGuid().ToString("N"));env["FINLEDGER_DB_PATH"]=Path.Combine(t,"check.db");env["FINLEDGER_EXPORT_DIR"]=Path.Combine(t,"exports");
#endif
 }return new Child(Venv(),"-m streamlit run "+Entry+" --server.headless true --server.address 127.0.0.1 --server.port "+Port+" --server.fileWatcherType none --browser.gatherUsageStats false",Root,env);}
 static bool WaitServer(Child p,int seconds){for(int i=0;i<seconds;i++){if(p.P.HasExited)return false;if(Health()&&HomeOk())return true;Thread.Sleep(1000);}return false;}
 [STAThread] static int Main(string[] args){if(Array.IndexOf(args,"--verify")>=0){try{if(!Ready())throw new Exception("Dependencies missing");if(!OpenPort())throw new Exception("Port occupied");using(var p=CreateServer(true)){if(!WaitServer(p,65))throw new Exception("Backend failed: "+p.LastError());}File.WriteAllText(Path.Combine(Home,"launcher-check.txt"),"PASS: "+Url+" health and HTTP 200; test backend closed.");return 0;}catch(Exception e){File.WriteAllText(Path.Combine(Home,"launcher-check.txt"),"FAIL: "+e.Message);return 1;}}
 bool first;using(var m=new Mutex(true,"Local\\Launcher_"+Port,out first)){if(!first){MessageBox.Show(AppName+" zaten açık.",AppName);return 0;}Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Application.Run(new ProjectLauncher());}return 0;}
 class Child:IDisposable{
  public Process P; IntPtr job; string last=""; object gate=new object();
  public Child(string exe,string args,string cwd,Dictionary<string,string> env){var si=new ProcessStartInfo(exe,args){WorkingDirectory=cwd,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};if(env!=null)foreach(var item in env)si.EnvironmentVariables[item.Key]=item.Value;P=new Process{StartInfo=si};P.ErrorDataReceived+=(s,e)=>{if(!String.IsNullOrWhiteSpace(e.Data))lock(gate)last=e.Data.Length>300?e.Data.Substring(0,300):e.Data;};P.OutputDataReceived+=(s,e)=>{};job=CreateJobObject(IntPtr.Zero,null);if(job==IntPtr.Zero)throw new Exception("Windows süreç denetimi açılamadı.");var info=new Ext();info.Basic.Flags=0x2000;int len=Marshal.SizeOf(typeof(Ext));IntPtr ptr=Marshal.AllocHGlobal(len);try{Marshal.StructureToPtr(info,ptr,false);if(!SetInformationJobObject(job,9,ptr,(uint)len))throw new Exception("Windows süreç denetimi ayarlanamadı.");}finally{Marshal.FreeHGlobal(ptr);}try{P.Start();if(!AssignProcessToJobObject(job,P.Handle)){if(!P.HasExited)P.Kill();throw new Exception("İşlem güvenli şekilde başlatılamadı.");}P.BeginOutputReadLine();P.BeginErrorReadLine();}catch{Dispose();throw;}}
  public string LastError(){lock(gate)return last;}
  public void Dispose(){if(job!=IntPtr.Zero){CloseHandle(job);job=IntPtr.Zero;}try{if(P!=null&&!P.HasExited){P.Kill();P.WaitForExit(2000);}}catch{}try{P.Dispose();}catch{}}
 }
 [StructLayout(LayoutKind.Sequential)] struct Basic{public long ProcessTime,JobTime;public uint Flags;public UIntPtr Min,Max;public uint Limit;public UIntPtr Affinity;public uint Priority,Schedule;}
 [StructLayout(LayoutKind.Sequential)] struct IO{public ulong R,W,O,RB,WB,OB;}
 [StructLayout(LayoutKind.Sequential)] struct Ext{public Basic Basic;public IO Io;public UIntPtr Mem,JobMem,Peak,PeakJob;}
 [DllImport("kernel32.dll",SetLastError=true)] static extern IntPtr CreateJobObject(IntPtr a,string name);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool SetInformationJobObject(IntPtr h,int n,IntPtr p,uint len);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr h,IntPtr p);
 [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
}
