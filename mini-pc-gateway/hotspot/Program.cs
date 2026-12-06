using System.Diagnostics;
using System.Net;
using System.Net.Http.Headers;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Windows.Devices.WiFiDirect;

namespace Zhishao.Field;

internal record Settings(string User, string Password, string Token, string Ssid = "Zhishao-Field", string Psk = "",string Server="https://123.249.30.2",string Gateway="",string Site="");
internal record Node(string Key,string Client,string Peer,string IP,string Decision,string Seen,bool Online);
internal record Snapshot(Node[] Devices, ulong Pending, ulong Uploaded, ulong Rejected);
internal record Peer(string ID,string Local,string Remote);
internal record Lease(string Name, WiFiDirectDevice Device);

internal static class Program {
    [STAThread] static void Main(){ ApplicationConfiguration.Initialize(); Application.Run(new FieldWindow()); }
}

internal sealed class FieldWindow : Form {
    readonly string configPath=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ZhishaoEdge","gateway.config");
    readonly TextBox ssid=new(), psk=new(){UseSystemPasswordChar=true}, user=new(), pass=new(){UseSystemPasswordChar=true}, token=new(){UseSystemPasswordChar=true};
    readonly TextBox server=new(),gateway=new(),site=new();
    readonly Button import=new(){Text="从剪贴板导入",AutoSize=true};
    string Origin(){
        if(!Uri.TryCreate(server.Text.Trim(),UriKind.Absolute,out var uri)||uri.Scheme!="https"||uri.UserInfo!=""||uri.PathAndQuery!="/"||uri.Fragment!="")throw new ArgumentException("请填写 HTTPS 服务器根地址");
        return uri.GetLeftPart(UriPartial.Authority);
    }
    void Import(){
        try{
            using var doc=JsonDocument.Parse(Clipboard.GetText());var r=doc.RootElement;
            var host=r.GetProperty("Server").GetString();var id=r.GetProperty("Gateway").GetString();var key=r.GetProperty("Token").GetString();var station=r.GetProperty("Site").GetString();
            if(string.IsNullOrEmpty(host)||string.IsNullOrEmpty(id)||key?.StartsWith("zfg_")!=true)throw new InvalidDataException();
            if(MessageBox.Show($"服务器 {host}\n网关 {id} · 站点 {station}\n首次绑定会将原有未绑定队列发送至此网关，确认导入？","导入配置",MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
            server.Text=host;gateway.Text=id;site.Text=station;token.Text=key;state.Text="配置已导入，请测试密钥并保存启动。";
        }catch(Exception){state.Text="导入失败，请从网站复制完整配置。";}
    }
    readonly Label state=new(){AutoSize=true, MaximumSize=new Size(850,0)}, totals=new(){AutoSize=true};
    readonly ListView list=new(){View=View.Details,FullRowSelect=true,MultiSelect=false,HideSelection=false,Dock=DockStyle.Fill};
    readonly Button start=new(){Text="保存并启动",AutoSize=true}, stop=new(){Text="停止网关",AutoSize=true}, allow=new(){Text="允许交换数据",AutoSize=true}, block=new(){Text="拒绝 / 撤销",AutoSize=true};
    readonly Dictionary<string,Lease> leases=new(); readonly HashSet<string> opening=new();
    WiFiDirectAdvertisementPublisher? publisher; WiFiDirectConnectionListener? listener; Process? worker;
    Snapshot current=new([],0,0,0); bool busy, shuttingDown, configReadable=true; int generation;
    readonly System.Windows.Forms.Timer timer=new(){Interval=3000};
    readonly HttpClient http=new(new HttpClientHandler{AllowAutoRedirect=false}){Timeout=TimeSpan.FromSeconds(10)};
    public FieldWindow(){
        Text="智哨防灾 · 现场网关"; MinimumSize=new Size(660,650);Size=new Size(900,790);StartPosition=FormStartPosition.CenterScreen;Font=new Font("Microsoft YaHei UI",10);BackColor=Color.FromArgb(243,247,245);
        var layout=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(20),ColumnCount=1,RowCount=7};Controls.Add(layout);
        for(int i=0;i<7;i++)layout.RowStyles.Add(i==4?new RowStyle(SizeType.Percent,100):new RowStyle(SizeType.AutoSize));
        layout.Controls.Add(new Label{Text="现场设备网关",Font=new Font(Font.FontFamily,21,FontStyle.Bold),AutoSize=true},0,0);
        var fields=new TableLayoutPanel{Dock=DockStyle.Top,AutoSize=true,ColumnCount=4,Padding=new Padding(0,8,0,5)};
        fields.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));fields.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));fields.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));fields.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));
        void Field(string label,TextBox box,int x,int y){fields.Controls.Add(new Label{Text=label,AutoSize=true,Anchor=AnchorStyles.Left},x,y);box.Dock=DockStyle.Fill;fields.Controls.Add(box,x+1,y);}
        Field("热点名称",ssid,0,0);Field("热点密码",psk,2,0);Field("MQTT 用户",user,0,1);Field("MQTT 密码",pass,2,1);Field("云端 API 密钥",token,0,2);token.PlaceholderText="可留空，先离线采集";
        Field("HTTPS 服务器",server,0,3);Field("网关编号",gateway,2,3);Field("监测站",site,0,4);import.Click+=(_,_)=>Import();fields.Controls.Add(import,3,4);
        var cloud=new LinkLabel{Text="打开网站签发密钥",AutoSize=true};cloud.LinkClicked+=(_,_)=>Process.Start(new ProcessStartInfo("https://123.249.30.2/gateway-keys"){UseShellExecute=true}); fields.Controls.Add(cloud,2,2);fields.SetColumnSpan(cloud,2);layout.Controls.Add(fields,0,1);
        var buttons=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Top};var check=new Button{Text="测试云端密钥",AutoSize=true};var reveal=new CheckBox{Text="显示热点密码",AutoSize=true};reveal.CheckedChanged+=(_,_)=>psk.UseSystemPasswordChar=!reveal.Checked;buttons.Controls.AddRange([start,stop,check,reveal]);layout.Controls.Add(buttons,0,2);layout.Controls.Add(state,0,3);
        foreach(var (title,width) in new[]{("设备 / MQTT ID",210),("来自热点的 IP",155),("连接",125),("数据权限",110),("上次 MQTT 接入",180)})list.Columns.Add(title,width);
        layout.Controls.Add(list,0,4);var actions=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Top};actions.Controls.AddRange([allow,block]);layout.Controls.Add(actions,0,5);layout.Controls.Add(totals,0,6);
        start.Click+=(_,_)=>StartGateway();stop.Click+=(_,_)=>StopGateway("网关已停止");allow.Click+=(_,_)=>Decide("approved");block.Click+=(_,_)=>Decide("blocked");list.SelectedIndexChanged+=(_,_)=>UpdateButtons();check.Click+=async(_,_)=>await CheckKey();
        timer.Tick+=(_,_)=>RefreshPeers();FormClosing+=(_,_)=>{shuttingDown=true;StopGateway("关闭中");http.Dispose();};
        Shown+=(_,_)=>{if(LoadSettings())StartGateway();else if(configReadable)state.Text="首次使用：填写板端预设，保存并启动热点。";}; UpdateButtons();
    }
    bool LoadSettings(){
        Settings c=new("node01-stage23-test-pub","","", "Zhishao-Field",Convert.ToHexString(RandomNumberGenerator.GetBytes(9)));
        bool exists=File.Exists(configPath);
        if(exists){try{var data=ProtectedData.Unprotect(File.ReadAllBytes(configPath),null,DataProtectionScope.CurrentUser);c=JsonSerializer.Deserialize<Settings>(data)??throw new InvalidDataException();}catch(Exception ex){configReadable=false;state.Text="原配置解密失败，请使用原 Windows 账户。"+ex.Message;UpdateButtons();return false;}}
        ssid.Text=c.Ssid??"Zhishao-Field";psk.Text=c.Psk??"";user.Text=c.User;pass.Text=c.Password;token.Text=c.Token;server.Text=c.Server??"https://123.249.30.2";gateway.Text=c.Gateway;site.Text=c.Site;
        return exists && psk.Text.Length>=8;
    }
    void Save(){
        if(string.IsNullOrWhiteSpace(ssid.Text)||Encoding.UTF8.GetByteCount(ssid.Text)>32||psk.Text.Length is <8 or >63||psk.Text.Any(c=>c<' '||c>'~')||string.IsNullOrWhiteSpace(user.Text)||pass.Text.Length==0)throw new ArgumentException("请填 1–32 字节的热点名称、8–63 位可打印 ASCII 热点密码及板端 MQTT 账号密码。");
        Directory.CreateDirectory(Path.GetDirectoryName(configPath)!);var cfg=new Settings(user.Text.Trim(),pass.Text,token.Text.Trim(),ssid.Text,psk.Text,Origin(),gateway.Text.Trim(),site.Text.Trim());var bytes=ProtectedData.Protect(JsonSerializer.SerializeToUtf8Bytes(cfg),null,DataProtectionScope.CurrentUser);var tmp=configPath+"."+Guid.NewGuid().ToString("N");try{File.WriteAllBytes(tmp,bytes);File.Move(tmp,configPath,true);}finally{File.Delete(tmp);}
    }
    void UI(Action action){if(shuttingDown||!IsHandleCreated)return;try{BeginInvoke(action);}catch(InvalidOperationException){}}
    void StartGateway(){if(busy||!configReadable)return;try{
        Save();busy=true;UpdateButtons();int run=++generation;state.Text="正在启动 MQTT 接收器和 Wi-Fi 热点…";
        worker=new Process{StartInfo=new ProcessStartInfo(Path.Combine(AppContext.BaseDirectory,"ZhishaoGateway.exe"),"field"){UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8,StandardInputEncoding=new UTF8Encoding(false)},EnableRaisingEvents=true};
        string last=""; worker.OutputDataReceived+=(_,e)=>{if(e.Data?.StartsWith("@field ")==true){try{var s=JsonSerializer.Deserialize<Snapshot>(e.Data[7..]);UI(()=>{if(run==generation&&s!=null){current=s;Render();}});}catch(JsonException){}}else if(e.Data?.StartsWith("@error ")==true)UI(()=>{if(run==generation)state.Text=e.Data[7..];});};
        worker.ErrorDataReceived+=(_,e)=>{if(e.Data!=null){last=e.Data;if(e.Data.Contains("上云等待")||e.Data.Contains("本地写盘失败"))UI(()=>{if(run==generation)state.Text=e.Data;});}};
        worker.Exited+=(_,_)=>UI(()=>{if(run==generation)StopGateway("接收器退出，请检查 1883 端口或是否已启动另一份网关。 "+last);});worker.Start();worker.BeginOutputReadLine();worker.BeginErrorReadLine();
        publisher=new();publisher.Advertisement.IsAutonomousGroupOwnerEnabled=true;var legacy=publisher.Advertisement.LegacySettings;legacy.IsEnabled=true;legacy.Ssid=ssid.Text;legacy.Passphrase.Password=psk.Text;
        publisher.StatusChanged+=(p,e)=>UI(()=>{if(run!=generation)return;if(e.Status==WiFiDirectAdvertisementPublisherStatus.Started){state.Text="热点已启动 · "+ssid.Text+"。等待 ESP32 接入。";timer.Start();}else if(e.Status==WiFiDirectAdvertisementPublisherStatus.Aborted||e.Status==WiFiDirectAdvertisementPublisherStatus.Stopped)StopGateway("热点已停止。系统状态："+e.Error+"。检查无线网卡、无线开关与驱动，并关闭冲突的系统移动热点。");});
        listener=new();listener.ConnectionRequested+=(_,args)=>{try{var req=args.GetConnectionRequest();UI(()=>Associate(req,run));}catch(Exception ex){UI(()=>{if(run==generation)state.Text=ex.Message;});}};publisher.Start();
    }catch(Exception ex){StopGateway("启动失败："+ex.Message);}}
    async void Associate(WiFiDirectConnectionRequest req,int run){using(req){if(run!=generation)return;var info=req.DeviceInformation;string id=info.Id;if(leases.ContainsKey(id)||!opening.Add(id))return;try{
        var d=await WiFiDirectDevice.FromIdAsync(id);if(d==null)return;if(run!=generation){d.Dispose();return;}leases[id]=new(info.Name,d);d.ConnectionStatusChanged+=(sender,_)=>UI(()=>{if(run!=generation||!leases.TryGetValue(id,out var cur)||cur.Device!=sender)return;if(sender.ConnectionStatus==WiFiDirectConnectionStatus.Disconnected){leases.Remove(id);sender.Dispose();RefreshPeers();}});RefreshPeers();
    }catch(Exception ex){if(run==generation)state.Text="无线终端接入失败："+ex.Message;}finally{if(run==generation)opening.Remove(id);}}}
    List<Peer> Endpoints(){List<Peer> result=[];foreach(var (id,lease) in leases){try{foreach(var p in lease.Device.GetConnectionEndpointPairs()){var local=p.LocalHostName?.CanonicalName;var remote=p.RemoteHostName?.CanonicalName;if(IPAddress.TryParse(local,out var l)&&IPAddress.TryParse(remote,out var r)&&l.AddressFamily==AddressFamily.InterNetwork && r.AddressFamily==AddressFamily.InterNetwork)result.Add(new(id,local!,remote!));}}catch(Exception){/* During disconnect the native object may already be closed. */}}return result;}
    List<Peer> peers=[];
    void Send(object cmd){if(worker is not {HasExited:false})return;try{worker.StandardInput.WriteLine(JsonSerializer.Serialize(cmd));worker.StandardInput.Flush();}catch(IOException){}}
    void RefreshPeers(){if(!busy)return;peers=Endpoints();Send(new{Action="peers",Peers=peers});Render();}
    void Decide(string action){if(list.SelectedItems.Count==1&&list.SelectedItems[0].Tag is string key)Send(new{Action=action,Key=key});}
    void UpdateButtons(){start.Enabled=!busy&&configReadable;stop.Enabled=busy;import.Enabled=!busy;foreach(var f in new[]{ssid,psk,user,pass,token,server,gateway,site})f.ReadOnly=busy;allow.Enabled=block.Enabled=busy&&list.SelectedItems.Count==1&&list.SelectedItems[0].Tag is string;}
    void Render(){var selected=list.SelectedItems.Count==1?list.SelectedItems[0].Tag as string:null;list.BeginUpdate();list.Items.Clear();foreach(var d in current.Devices){string verdict=d.Decision switch{"approved"=>"已批准","blocked"=>"已拒绝",_=>"待确认"};bool linked=leases.ContainsKey(d.Peer);var row=new ListViewItem(new[]{d.Client,d.IP,d.Online?"MQTT 已连接":linked?"Wi-Fi 已关联":"离线",verdict,DateTimeOffset.TryParse(d.Seen,out var t)?t.ToLocalTime().ToString("MM-dd HH:mm:ss"):""}){Tag=d.Key};list.Items.Add(row);if(d.Key==selected)row.Selected=true;}
        foreach(var (id,l) in leases)if(!current.Devices.Any(d=>d.Peer==id))list.Items.Add(new ListViewItem(new[]{l.Name,peers.Find(p=>p.ID==id)?.Remote??"分配中","Wi-Fi 已关联","等待 MQTT",""}));list.EndUpdate();var addr=string.Join(", ",peers.Select(p=>p.Local).Distinct());totals.Text=$"待传 {current.Pending}    已确认 {current.Uploaded}    已隔离 {current.Rejected}"+(addr.Length>0?$"    热点 MQTT 地址 {addr}:1883":"");UpdateButtons();}
    void StopGateway(string why){generation++;busy=false;timer.Stop();listener=null;try{publisher?.Stop();}catch(Exception){}publisher=null;foreach(var l in leases.Values)l.Device.Dispose();leases.Clear();opening.Clear();peers.Clear();if(worker!=null){try{if(!worker.HasExited){Send(new{Action="stop"});worker.StandardInput.Close();if(!worker.WaitForExit(2500))worker.Kill(true);}}catch(InvalidOperationException){}finally{worker.Dispose();worker=null;}}current=new([],0,0,0);Render();state.Text=why;}
    async Task CheckKey(){var k=token.Text.Trim();if(k.Length==0){state.Text="尚未填写云端密钥，可离线采集。";return;}try{using var req=new HttpRequestMessage(HttpMethod.Get,Origin()+"/api/v1/edge/"+(k.StartsWith("zfg_")?"identity":"status"));req.Headers.Authorization=new AuthenticationHeaderValue("Bearer",k);using var res=await http.SendAsync(req);if(!res.IsSuccessStatusCode){state.Text="云端验证失败：HTTP "+(int)res.StatusCode;return;}using var doc=JsonDocument.Parse(await res.Content.ReadAsStringAsync());var root=doc.RootElement;var id=root.GetProperty("gateway_id").GetString();var station=root.TryGetProperty("site",out var st)?st.GetString():null;
        if((gateway.Text.Length>0&&gateway.Text!=id)||(site.Text.Length>0&&site.Text!=station)){state.Text="密钥对应的网关或站点不匹配";return;}
        gateway.Text=id;site.Text=station;state.Text=$"云端已连接 · {id} · {station}";}catch(Exception e){if(!shuttingDown)state.Text="暂时无法连接云端："+e.Message;}}
}
