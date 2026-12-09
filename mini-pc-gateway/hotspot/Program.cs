using System.Diagnostics;
using System.Net;
using System.Net.Http.Headers;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Windows.Devices.WiFiDirect;
using Windows.Networking;
using Windows.Networking.Connectivity;
using Windows.Networking.NetworkOperators;

namespace Zhishao.Field;

internal record Settings(string Token="",string Server="https://123.249.30.2",string Gateway="",string Site="");
internal record Node(string Key,string Client,string Peer,string IP,string Decision,string Seen,bool Online,bool Field,string? Hardware);
internal record RouteStatus(string Path, string State, DateTimeOffset At);
internal record Snapshot(Node[] Devices, ulong Pending, ulong Uploaded, ulong Rejected,
    Dictionary<string,RouteStatus>? Routes = null);
internal record Peer(string ID,string Local,string Remote);
internal record Lease(string Name, WiFiDirectDevice Device);
internal record TetheredClient(string Id, string Name, string? Address);

internal static class Program {
    [STAThread] static void Main(){ ApplicationConfiguration.Initialize(); Application.Run(new FieldWindow()); }
}

internal sealed class FieldWindow : Form {
    readonly string configPath=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ZhishaoEdge","gateway.config");
    readonly TextBox token=new(){UseSystemPasswordChar=true};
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
    readonly Label linkStatus=new(){AutoSize=true,MaximumSize=new Size(850,0)};
    readonly Label hotspotStatus=new(){AutoSize=true, MaximumSize=new Size(850,0)};
    readonly ListView list=new(){View=View.Details,FullRowSelect=true,MultiSelect=false,HideSelection=false,Dock=DockStyle.Fill};
    readonly Button start=new(){Text="保存并启动",AutoSize=true}, stop=new(){Text="停止网关",AutoSize=true}, allow=new(){Text="输入机器码配对",AutoSize=true}, block=new(){Text="拒绝 / 撤销",AutoSize=true};
    readonly Dictionary<string,Lease> leases=new(); readonly HashSet<string> opening=new();
    WiFiDirectAdvertisementPublisher? publisher; WiFiDirectConnectionListener? listener; Process? worker;
    NetworkOperatorTetheringManager? tethering;
    Guid? upstreamAdapter;
    bool ownsTethering;
    List<TetheredClient> tetheredClients=[];
    Task hotspotStartup=Task.CompletedTask, gatewayShutdown=Task.CompletedTask;
    Snapshot current=new([],0,0,0); bool busy, stopping, closeRequested, shuttingDown, configReadable=true; int generation;
    readonly System.Windows.Forms.Timer timer=new(){Interval=3000};
    readonly HttpClient http=new(new HttpClientHandler{AllowAutoRedirect=false}){Timeout=TimeSpan.FromSeconds(10)};
    public FieldWindow(){
        Text="智哨防灾 · 现场网关 3.1 · 多链路"; MinimumSize=new Size(660,650);Size=new Size(900,790);StartPosition=FormStartPosition.CenterScreen;Font=new Font("Microsoft YaHei UI",10);BackColor=Color.FromArgb(243,247,245);
        var layout=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(20),ColumnCount=1,RowCount=7};Controls.Add(layout);
        for(int i=0;i<7;i++)layout.RowStyles.Add(i==4?new RowStyle(SizeType.Percent,100):new RowStyle(SizeType.AutoSize));
        layout.Controls.Add(new Label{Text="现场设备网关",Font=new Font(Font.FontFamily,21,FontStyle.Bold),AutoSize=true},0,0);
        var fields=new TableLayoutPanel{Dock=DockStyle.Top,AutoSize=true,ColumnCount=4,Padding=new Padding(0,8,0,5)};
        fields.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));fields.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));fields.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));fields.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));
        void Field(string label,TextBox box,int x,int y){fields.Controls.Add(new Label{Text=label,AutoSize=true,Anchor=AnchorStyles.Left},x,y);box.Dock=DockStyle.Fill;fields.Controls.Add(box,x+1,y);}
        var fixedNetwork=new Label{Text=$"热点  {FieldCredentials.Ssid}    ·    配对时请准备设备的八位机器码",AutoSize=true};
        fields.Controls.Add(fixedNetwork,0,0);fields.SetColumnSpan(fixedNetwork,4);
        Field("云端 API 密钥",token,0,2);token.PlaceholderText="可留空，先离线采集";
        Field("HTTPS 服务器",server,0,3);Field("网关编号",gateway,2,3);Field("监测站",site,0,4);import.Click+=(_,_)=>Import();fields.Controls.Add(import,3,4);
        var cloud=new LinkLabel{Text="打开网站签发密钥",AutoSize=true};cloud.LinkClicked+=(_,_)=>Process.Start(new ProcessStartInfo("https://123.249.30.2/gateway-keys"){UseShellExecute=true}); fields.Controls.Add(cloud,2,2);fields.SetColumnSpan(cloud,2);layout.Controls.Add(fields,0,1);
        var buttons=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Top};var check=new Button{Text="测试云端密钥",AutoSize=true};buttons.Controls.AddRange([start,stop,check]);layout.Controls.Add(buttons,0,2);
        var statusPanel=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Top,FlowDirection=FlowDirection.TopDown,WrapContents=false};
        statusPanel.Controls.AddRange([hotspotStatus,linkStatus,state]);layout.Controls.Add(statusPanel,0,3);
        foreach(var (title,width) in new[]{("遥测设备编号",160),("板号 / 标签",170),("来自热点的 IP",155),("连接",125),("数据权限",110),("上次 MQTT 接入",180)})list.Columns.Add(title,width);
        layout.Controls.Add(list,0,4);var actions=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Top};actions.Controls.AddRange([allow,block]);layout.Controls.Add(actions,0,5);layout.Controls.Add(totals,0,6);
        start.Click+=(_,_)=>StartGateway();stop.Click+=async(_,_)=>await StopGatewayAsync("网关已停止");allow.Click+=(_,_)=>Decide("approved");block.Click+=(_,_)=>Decide("blocked");list.SelectedIndexChanged+=(_,_)=>UpdateButtons();check.Click+=async(_,_)=>await CheckKey();
        timer.Tick+=(_,_)=>RefreshPeers();
        FormClosing+=async(_,e)=>{
            if(shuttingDown)return;
            e.Cancel=true;
            if(closeRequested)return;
            closeRequested=true;
            // Do not exit while a native start is in flight. It could leave the hotspot running.
            await StopGatewayAsync("关闭中");
            await Task.Yield();
            shuttingDown=true;http.Dispose();Close();
        };
        Shown+=(_,_)=>{if(LoadSettings())StartGateway();}; UpdateButtons();
    }
    bool LoadSettings(){
        Settings c=new();
        bool exists=File.Exists(configPath);
        if(exists){try{var data=ProtectedData.Unprotect(File.ReadAllBytes(configPath),null,DataProtectionScope.CurrentUser);c=JsonSerializer.Deserialize<Settings>(data)??throw new InvalidDataException();}catch(Exception ex){configReadable=false;state.Text="原配置解密失败，请使用原 Windows 账户。"+ex.Message;UpdateButtons();return false;}}
        token.Text=c.Token;server.Text=c.Server??"https://123.249.30.2";gateway.Text=c.Gateway;site.Text=c.Site;
        return true;
    }
    void Save(){
        Directory.CreateDirectory(Path.GetDirectoryName(configPath)!);var cfg=new Settings(token.Text.Trim(),Origin(),gateway.Text.Trim(),site.Text.Trim());var bytes=ProtectedData.Protect(JsonSerializer.SerializeToUtf8Bytes(cfg),null,DataProtectionScope.CurrentUser);var tmp=configPath+"."+Guid.NewGuid().ToString("N");try{File.WriteAllBytes(tmp,bytes);File.Move(tmp,configPath,true);}finally{File.Delete(tmp);}
    }
    void UI(Action action){if(shuttingDown||!IsHandleCreated)return;try{BeginInvoke(action);}catch(InvalidOperationException){}}
    void StartGateway(){if(busy||!configReadable)return;try{
        Save();busy=true;UpdateButtons();int run=++generation;state.Text="正在启动 MQTT 接收器…";
        hotspotStatus.Text="正在设置 2.4 GHz 移动热点…";Render();
        worker=new Process{StartInfo=new ProcessStartInfo(Path.Combine(AppContext.BaseDirectory,"ZhishaoGateway.exe"),"field"){UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8,StandardInputEncoding=new UTF8Encoding(false)},EnableRaisingEvents=true};
        string last=""; worker.OutputDataReceived+=(_,e)=>{if(e.Data?.StartsWith("@field ")==true){try{var s=JsonSerializer.Deserialize<Snapshot>(e.Data[7..]);UI(()=>{if(run==generation&&s!=null){current=s;Render();}});}catch(JsonException){}}else if(e.Data?.StartsWith("@error ")==true)UI(()=>{if(run==generation)state.Text=e.Data[7..];});};
        worker.ErrorDataReceived+=(_,e)=>{if(e.Data!=null){last=e.Data;if(e.Data.Contains("上云等待")||e.Data.Contains("本地写盘失败"))UI(()=>{if(run==generation)state.Text=e.Data;});}};
        worker.Exited+=(_,_)=>UI(()=>{if(run==generation)_=StopGatewayAsync("接收器退出，请检查 1883 端口或是否已启动另一份网关。 "+last);});worker.Start();worker.BeginOutputReadLine();worker.BeginErrorReadLine();
        hotspotStartup=StartHotspotAsync(run);
    }catch(Exception ex){_=StopGatewayAsync("启动失败："+ex.Message);}}
    async Task StartHotspotAsync(int run){
        try {
            var profile=NetworkInformation.GetInternetConnectionProfile()
                ?? NetworkInformation.GetConnectionProfiles()
                    .FirstOrDefault(p=>p.GetNetworkConnectivityLevel()!=NetworkConnectivityLevel.None);
            if(profile!=null && await StartMobileHotspotAsync(profile,run))return;
            if(run!=generation)return;
            StartDirectHotspot(run);
        } catch(Exception ex) {
            UI(()=>{if(run==generation)hotspotStatus.Text="热点启动失败："+ex.Message+"。云端补传继续。";});
        }
    }
    async Task<bool> StartMobileHotspotAsync(ConnectionProfile profile,int run){
        const TetheringWiFiBand band=TetheringWiFiBand.TwoPointFourGigahertz;
        var manager=NetworkOperatorTetheringManager.CreateFromConnectionProfile(profile);
        var config=manager.GetCurrentAccessPointConfiguration();
        if(manager.TetheringOperationalState==TetheringOperationalState.On){
            if(config.Ssid!=FieldCredentials.Ssid)
                throw new InvalidOperationException("Windows 正在共享另一个热点，请先关闭它再重试。");
            if(config.Band==band && config.Passphrase==FieldCredentials.Password){
                UseMobileHotspot(manager,profile,owned:false);
                return true;
            }
        }
        if(!config.IsBandSupported(band))
            throw new InvalidOperationException("无线网卡不支持指定 2.4 GHz 移动热点。请检查驱动，或改用独立无线网卡。");
        if(manager.TetheringOperationalState==TetheringOperationalState.On){
            var stopResult=await manager.StopTetheringAsync();
            if(run!=generation)return true;
            if(stopResult.Status!=TetheringOperationStatus.Success)
                throw new InvalidOperationException($"无法停止原热点（{stopResult.Status}）。");
        }
        config.Ssid=FieldCredentials.Ssid;
        config.Passphrase=FieldCredentials.Password;
        config.Band=band;
        await manager.ConfigureAccessPointAsync(config);
        if(run!=generation)return true;
        if(manager.GetCurrentAccessPointConfiguration().Band!=band)
            throw new InvalidOperationException("Windows 未保留 2.4 GHz 设置。");
        var result=await manager.StartTetheringAsync();
        if(result.Status!=TetheringOperationStatus.Success){
            if(result.Status==TetheringOperationStatus.NetworkLimitedConnectivity
                && manager.TetheringOperationalState==TetheringOperationalState.Off
                && profile.GetNetworkConnectivityLevel()!=NetworkConnectivityLevel.InternetAccess)
                return false;
            throw new InvalidOperationException($"Windows 无法启动 2.4 GHz 热点（{result.Status}）。若当前通过 5 GHz Wi-Fi 上网，可改用网线或 USB 网络后重试。");
        }
        // Shutdown waits for this task and cleans up an owned hotspot even if the user
        // presses Stop while StartTetheringAsync is still pending.
        tethering=manager;
        ownsTethering=true;
        if(run!=generation)return true;
        for(var attempt=0;attempt<10 && manager.TetheringOperationalState==TetheringOperationalState.InTransition;attempt++){
            await Task.Delay(500);
            if(run!=generation)return true;
        }
        var applied=manager.GetCurrentAccessPointConfiguration();
        if(manager.TetheringOperationalState!=TetheringOperationalState.On ||
            applied.Band!=band || applied.Ssid!=FieldCredentials.Ssid)
            throw new InvalidOperationException("无法确认已应用配套的 2.4 GHz 热点设置。");
        UseMobileHotspot(manager,profile,owned:true);
        return true;
    }
    void UseMobileHotspot(NetworkOperatorTetheringManager manager,ConnectionProfile profile,bool owned){
        tethering=manager;
        ownsTethering=owned;
        upstreamAdapter=profile.NetworkAdapter?.NetworkAdapterId;
        hotspotStatus.Text=$"移动热点已启动 · 已设为 2.4 GHz · {FieldCredentials.Ssid}";
        state.Text="等待 ESP32 接入。";
        timer.Start();
        RefreshPeers();
    }
    void StartDirectHotspot(int run){
        publisher=new();publisher.Advertisement.IsAutonomousGroupOwnerEnabled=true;var legacy=publisher.Advertisement.LegacySettings;legacy.IsEnabled=true;legacy.Ssid=FieldCredentials.Ssid;legacy.Passphrase.Password=FieldCredentials.Password;
        publisher.StatusChanged+=(p,e)=>UI(()=>{
            if(run!=generation)return;
            if(e.Status==WiFiDirectAdvertisementPublisherStatus.Started){
                hotspotStatus.Text=$"离线 Wi-Fi Direct · {FieldCredentials.Ssid} · 频段由无线网卡决定";
                state.Text="若 ESP32 搜不到热点，请核对网卡的 Wi-Fi Direct 频段。";
                timer.Start();
            }else if(e.Status==WiFiDirectAdvertisementPublisherStatus.Aborted||e.Status==WiFiDirectAdvertisementPublisherStatus.Stopped)
                { leases.Values.ToList().ForEach(lease=>lease.Device.Dispose());leases.Clear(); peers.Clear();Send(new{Action="peers",Peers=peers});hotspotStatus.Text="热点已停止。系统状态："+e.Error+"。云端补传继续。"; }
        });
        listener=new();listener.ConnectionRequested+=(_,args)=>{try{var req=args.GetConnectionRequest();UI(()=>Associate(req,run));}catch(Exception ex){UI(()=>{if(run==generation)state.Text=ex.Message;});}};publisher.Start();
    }
    async void Associate(WiFiDirectConnectionRequest req,int run){using(req){if(run!=generation)return;var info=req.DeviceInformation;string id=info.Id;if(leases.ContainsKey(id)||!opening.Add(id))return;try{
        var d=await WiFiDirectDevice.FromIdAsync(id);if(d==null)return;if(run!=generation){d.Dispose();return;}leases[id]=new(info.Name,d);d.ConnectionStatusChanged+=(sender,_)=>UI(()=>{if(run!=generation||!leases.TryGetValue(id,out var cur)||cur.Device!=sender)return;if(sender.ConnectionStatus==WiFiDirectConnectionStatus.Disconnected){leases.Remove(id);sender.Dispose();RefreshPeers();}});RefreshPeers();
    }catch(Exception ex){if(run==generation)state.Text="无线终端接入失败："+ex.Message;}finally{if(run==generation)opening.Remove(id);}}}
    [DllImport("iphlpapi.dll")]
    static extern uint GetBestInterface(uint destination, out uint index);

    static bool IsInSubnet(IPAddress address,IPAddress local,int prefixLength){
        if(prefixLength is <1 or >32)return false;
        var remoteBits=System.Buffers.Binary.BinaryPrimitives.ReadUInt32BigEndian(address.GetAddressBytes());
        var localBits=System.Buffers.Binary.BinaryPrimitives.ReadUInt32BigEndian(local.GetAddressBytes());
        return (remoteBits^localBits)>>(32-prefixLength)==0;
    }

    List<Peer> ReadTetheredPeers(NetworkOperatorTetheringManager manager){
        var clients=new List<TetheredClient>();
        var result=new List<Peer>();
        var interfaces=NetworkInterface.GetAllNetworkInterfaces()
            .Where(n=>n.OperationalStatus==OperationalStatus.Up &&
                n.Supports(NetworkInterfaceComponent.IPv4) && n.NetworkInterfaceType!=NetworkInterfaceType.Loopback &&
                (!Guid.TryParse(n.Id,out var adapterId) || adapterId!=upstreamAdapter))
            .Select(n=>n.GetIPProperties())
            .Where(p=>p.GetIPv4Properties()!=null)
            .ToDictionary(p=>(uint)p.GetIPv4Properties()!.Index,p=>p.UnicastAddresses);
        foreach(var client in manager.GetTetheringClients()){
            var mac=new string((client.MacAddress??"").Where(c=>c!=':' && c!='-' && !char.IsWhiteSpace(c)).ToArray());
            if(mac.Length!=12 || !mac.All(Uri.IsHexDigit))continue;
            var id="tether-"+mac.ToLowerInvariant();
            var hosts=client.HostNames;
            var name=hosts.FirstOrDefault(h=>h.Type==HostNameType.DomainName)?.CanonicalName??mac.ToLowerInvariant();
            string? address=null;
            foreach(var host in hosts){
                if(host.Type!=HostNameType.Ipv4 || !IPAddress.TryParse(host.CanonicalName,out var remote))continue;
                var bytes=remote.GetAddressBytes();
                if(bytes.Length!=4 || GetBestInterface(BitConverter.ToUInt32(bytes),out var index)!=0 ||
                    !interfaces.TryGetValue(index,out var locals))continue;
                var candidates=locals.Where(l=>l.Address.AddressFamily==AddressFamily.InterNetwork &&
                    !l.Address.Equals(remote) && IsInSubnet(remote,l.Address,l.PrefixLength)).ToArray();
                if(candidates.Length!=1)continue;
                address=remote.ToString();
                result.Add(new(id,candidates[0].Address.ToString(),address));
            }
            clients.Add(new(id,name,address));
        }
        tetheredClients=clients;
        // Do not approve a socket endpoint pair that Windows reports for two different clients.
        return result.GroupBy(p=>(p.Local,p.Remote)).Where(g=>g.All(p=>p.ID==g.First().ID))
            .Select(g=>g.First()).ToList();
    }
    List<Peer> Endpoints(){
        var manager=tethering;
        if(manager!=null){
            try{return ReadTetheredPeers(manager);}
            catch (Exception){tetheredClients.Clear();return [];}
        }
        List<Peer> result=[];
        foreach(var (id,lease) in leases){
            try{
                foreach(var p in lease.Device.GetConnectionEndpointPairs()){
                    if(IPAddress.TryParse(p.LocalHostName?.CanonicalName,out var local) &&
                        IPAddress.TryParse(p.RemoteHostName?.CanonicalName,out var remote) &&
                        local.AddressFamily==AddressFamily.InterNetwork && remote.AddressFamily==AddressFamily.InterNetwork)
                        result.Add(new(id,local.ToString(),remote.ToString()));
                }
            }catch(Exception){/* During disconnect the native object may already be closed. */}
        }
        return result;
    }
    List<Peer> peers=[];
    void Send(object cmd){if(worker is not {HasExited:false})return;try{worker.StandardInput.WriteLine(JsonSerializer.Serialize(cmd));worker.StandardInput.Flush();}catch(IOException){}}
    void RefreshPeers(){
        if(!busy || stopping)return;
        peers=Endpoints();Send(new{Action="peers",Peers=peers});Render();
        if(tethering==null)return;
        try{
            if(tethering.TetheringOperationalState==TetheringOperationalState.Off){
                hotspotStatus.Text="Windows 已关闭移动热点。上传和心跳继续；恢复热点可重新启动网关。";
                if(ownsTethering){
                    ownsTethering=false;tethering=null;upstreamAdapter=null;
                    tetheredClients.Clear();peers.Clear();Send(new{Action="peers",Peers=peers});
                }
            }
        }catch(COMException ex){
            state.Text="读取 Windows 热点状态失败："+ex.Message;
        }
    }
    void Decide(string action){
        if(list.SelectedItems.Count != 1 || list.SelectedItems[0].Tag is not string key) return;
        if(action == "blocked"){ Send(new{Action=action,Key=key}); return; }
        var device=current.Devices.FirstOrDefault(d=>d.Key==key);
        if(device is null || !device.Field) return;
        using var dialog=new Form{Text="首次配对",ClientSize=new Size(380,145),StartPosition=FormStartPosition.CenterParent,
            FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false,Font=Font};
        var prompt=new Label{Text=$"板号 {device.Hardware}\n请输入设备标签上的 8 位机器码",AutoSize=true,Left=14,Top=10};
        var code=new TextBox{Left=14,Top=59,Width=220,MaxLength=8,UseSystemPasswordChar=true,TabIndex=0};
        var pair=new Button{Text="配对",Left=174,Top=101,AutoSize=true,Enabled=false,DialogResult=DialogResult.OK};
        var cancel=new Button{Text="取消",Left=268,Top=101,AutoSize=true,DialogResult=DialogResult.Cancel};
        code.TextChanged+=(_,_)=>pair.Enabled=code.Text.Length==8 && code.Text.All(c=>c>='0' && c<='9');
        dialog.Controls.AddRange([prompt,code,pair,cancel]);dialog.AcceptButton=pair;dialog.CancelButton=cancel;dialog.ActiveControl=code;
        if(dialog.ShowDialog(this)==DialogResult.OK) Send(new{Action=action,Key=key,Code=code.Text});
        code.Clear();
    }
    void UpdateButtons(){
        start.Enabled=!busy&&!stopping&&configReadable;stop.Enabled=busy&&!stopping;import.Enabled=!busy&&!stopping;
        foreach(var f in new[]{token,server,gateway,site}) f.ReadOnly=busy;
        var selected=list.SelectedItems.Count==1 ? list.SelectedItems[0].Tag as string : null;
        var device=current.Devices.FirstOrDefault(d=>d.Key==selected);
        allow.Enabled=busy&&!stopping&&device is {Field:true}&&device.Decision!="approved";
        block.Enabled=busy&&!stopping&&device!=null&&device.Decision!="blocked";
    }
    string LinkDescription(string key){
        if(current.Routes?.TryGetValue(key,out var route)!=true || route==null)return "尚无请求";
        var name=string.IsNullOrEmpty(route.Path) ? "无可用出口" : route.Path;
        return $"{name} · {route.State} · {route.At.ToLocalTime():HH:mm:ss}";
    }
    void Render(){
        linkStatus.Text=busy && !stopping
            ? $"最近上传：{LinkDescription("telemetry")}    最近心跳：{LinkDescription("heartbeat")}"+
              (current.Routes?.ContainsKey("identity")==true ? $"\n身份验证：{LinkDescription("identity")}" : "")
            : "";
        var selected=list.SelectedItems.Count==1?list.SelectedItems[0].Tag as string:null;list.BeginUpdate();list.Items.Clear();foreach(var d in current.Devices){string verdict=d.Decision switch{"approved"=>"已批准","blocked"=>"已拒绝",_=>d.Field?"待配对":"旧版记录"};bool linked=leases.ContainsKey(d.Peer)||tetheredClients.Any(c=>c.Id==d.Peer);var row=new ListViewItem(new[]{d.Client,d.Hardware??"",d.IP,d.Online?"MQTT 已连接":linked?"Wi-Fi 已关联":"离线",verdict,DateTimeOffset.TryParse(d.Seen,out var t)?t.ToLocalTime().ToString("MM-dd HH:mm:ss"):""}){Tag=d.Key};list.Items.Add(row);if(d.Key==selected)row.Selected=true;}
        foreach(var (id,l) in leases)if(!current.Devices.Any(d=>d.Peer==id))list.Items.Add(new ListViewItem(new[]{l.Name,"",peers.Find(p=>p.ID==id)?.Remote??"分配中","Wi-Fi 已关联","等待 MQTT",""}));
        foreach(var client in tetheredClients)if(!current.Devices.Any(d=>d.Peer==client.Id))list.Items.Add(new ListViewItem(new[]{client.Name,"",client.Address??"分配中","Wi-Fi 已关联","等待 MQTT",""}));
        list.EndUpdate();var addr=string.Join(", ",peers.Select(p=>p.Local).Distinct());totals.Text=$"待传 {current.Pending}    已确认 {current.Uploaded}    已隔离 {current.Rejected}"+(addr.Length>0?$"    热点 MQTT 地址 {addr}:1883":"");UpdateButtons();}
    Task StopGatewayAsync(string reason){
        if(stopping)return gatewayShutdown;
        stopping=true;
        generation++;
        timer.Stop();
        UpdateButtons();
        hotspotStatus.Text="";
        state.Text=reason;
        return gatewayShutdown=ReleaseGatewayAsync(reason);
    }
    async Task ReleaseGatewayAsync(string reason){
        await hotspotStartup;
        listener=null;
        try{publisher?.Stop();}catch(Exception){}
        publisher=null;
        if(tethering!=null && ownsTethering){
            try{
                if(tethering.TetheringOperationalState!=TetheringOperationalState.Off){
                    var result=await tethering.StopTetheringAsync();
                    if(result.Status!=TetheringOperationStatus.Success)
                        reason+=$" Windows 热点关闭失败（{result.Status}）。";
                }
            }catch(Exception ex){reason+=" Windows 热点关闭失败："+ex.Message;}
        }
        tethering=null;upstreamAdapter=null;ownsTethering=false;tetheredClients.Clear();
        foreach(var l in leases.Values)l.Device.Dispose();
        leases.Clear();opening.Clear();peers.Clear();
        if(worker!=null){
            try{
                if(!worker.HasExited){
                    Send(new{Action="stop"});
                    worker.StandardInput.Close();
                    if(!worker.WaitForExit(2500))worker.Kill(true);
                }
            }catch(InvalidOperationException){}catch(IOException){}
            finally{worker.Dispose();worker=null;}
        }
        busy=false;stopping=false;current=new([],0,0,0);Render();state.Text=reason;
    }
    async Task CheckKey(){var k=token.Text.Trim();if(k.Length==0){state.Text="尚未填写云端密钥，可离线采集。";return;}try{using var req=new HttpRequestMessage(HttpMethod.Get,Origin()+"/api/v1/edge/"+(k.StartsWith("zfg_")?"identity":"status"));req.Headers.Authorization=new AuthenticationHeaderValue("Bearer",k);using var res=await http.SendAsync(req);if(!res.IsSuccessStatusCode){state.Text="云端验证失败：HTTP "+(int)res.StatusCode;return;}using var doc=JsonDocument.Parse(await res.Content.ReadAsStringAsync());var root=doc.RootElement;var id=root.GetProperty("gateway_id").GetString();var station=root.TryGetProperty("site",out var st)?st.GetString():null;
        if((gateway.Text.Length>0&&gateway.Text!=id)||(site.Text.Length>0&&site.Text!=station)){state.Text="密钥对应的网关或站点不匹配";return;}
        gateway.Text=id;site.Text=station;state.Text=$"云端已连接 · {id} · {station}";}catch(Exception e){if(!shuttingDown)state.Text="暂时无法连接云端："+e.Message;}}
}
