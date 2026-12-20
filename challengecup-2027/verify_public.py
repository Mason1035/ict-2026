"""只读核查挑战杯公开版。Python 3.10+，依赖见 README。默认离线，--git 另查本机 Git 对象。"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import posixpath
import re
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

from docx import Document
from openpyxl import load_workbook
from PIL import Image
from pptx import Presentation
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent
REV = 'eaccd34ec2d691c38dc8f37382621a18185a546c'
OLD = '8a650eb7bea84fc7965f6a5083fcb006d6967ac3'
MANIFEST = ROOT / 'SHA256SUMS.txt'
counts = Counter()
failures = []
texts, images, books, csvs = {}, {}, {}, {}
private = {
    '私人邮箱': r'[\w.+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',
    '链接凭据': r'bearer\s+[a-z0-9_.=-]{18,}|[?&](?:access_token|secret|signature|password|key|token)=[a-z0-9_.%-]{10,}',
    '手机号': r'(?<![a-zA-Z0-9.])(?:\+?86[- ]?)?1[3-9]\d[- ]?\d{4}[- ]?\d{4}(?![0-9A-Za-z])',
    '身份证': r'(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[012])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)',
    '学号或订单': r'(?:学号|订单号|交易号|机器码)[ \t:：为#]*\d{7,}|(?<![\d.a-zA-Z])20(?:1|2)\d{7,10}(?![\da-zA-Z])|(?<![\da-zA-Z.])\d{15,24}(?![\da-zA-Z])',
    '住址': r'(?:收货地址|宿舍地址|本人常住地址|家庭住址)[：: \t]*(?:[\u4e00-\u9fff]{2,10}(?:省|市|区|县|路|街)|\d{2}栋)',
    '凭据': r'-----BEGIN (?:\w+ )?PRIVATE KEY-----|(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[a-zA-Z0-9]{24,}|github_pat_[\w]{35,}|(?:secret[_-]?key|access[_-]?key|password|api[_-]?key|token|密钥|密码|云账号)\s*[=:：]\s*["\x27]?[a-zA-Z0-9./_+-]{7,}|https?://\S+?:\S+?@',
    '本机路径': r'(?:file:///[A-Z]:/|[A-Z]:[\\/]Users[\\/]|/(?:home|Users)/[\w.-]+/)',
}
redlines = {
    '旧结论': r'尚缺完整整机|(?:暂无|没有|缺少|尚缺)实物照片|仅短时诊断无闭环|网关强绑定Atlas|尚未取得实付|整机成本待填',
    '财务预测': r'营业收入|利润表|预计盈利|利润预测|融资估值|成立公司|投资回报率|\bROI\b|营收预测|盈利预测',
    '实装误述': r'(?:RDS[/和+]DCS|V2-Lite|V2-Cam|国产Linux边缘板|现场实时视觉)(?:已|已经)(?:在生产环境|正式|完成)?(?:上线|落地|投产|实测通过|交付|验收通过)|V1(?:单节点|节点)(?:成本|实付)(?:为)?300[–—-]600',
    '虚构指标': r'(?:滑坡检出率|误报率|预警提前量)(?:达到|为|=|约)\d+(?:\.\d+)?(?:%|分钟|秒)|(?:real_world_validated|formal_training_ready|calibrated)=true',
    '公式异常': r'#(?:REF!|DIV/0!|VALUE!|NAME\?|NUM!|NULL!|N/A\b|SPILL!|CALC!)',
}
def check(ok, context):
    if not ok:
        failures.append(str(context))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def rel(p):
    return p.relative_to(ROOT).as_posix()

def get(n, pattern):
    matches = list(next(ROOT.glob(f'{n:02d}_*')).rglob(pattern))
    if len(matches) != 1:
        raise ValueError(f'{n} {pattern} 应唯一')
    return matches[0]

def compact(t):
    return re.sub(r'[\s,，\u200b]', '', t)

def scan(p, value, *, prose=True):
    # 先识别完整的哈希与嵌入路径，避免随机数字串被当作联系方式。
    t = re.sub(r'(?<![0-9a-f])[0-9a-f]{32,128}(?![0-9a-f])', '', value, flags=re.I)
    for tag, pat in private.items():
        check(not re.search(pat, t, re.I), f'{rel(p)} 疑似{tag}')
    if prose:
        s = compact(t)
        for tag, pat in redlines.items():
            check(not re.search(pat, s, re.I), f'{rel(p)} {tag}')

def office(p):
    chunks, meta, media, referenced = [], [], set(), set()
    with zipfile.ZipFile(p) as z:
        entries = set(z.namelist())
        check(len(entries) == len(z.namelist()) and not z.testzip(), rel(p)+' ZIP')
        for name in sorted(entries):
            if name.endswith('/'):
                continue
            check(not name.lower().endswith(('.bin','.xlsm','.zip','.exe','.docm')) and
                  not any(v in name for v in ('/embeddings/','/comments','/persons/','/people.')),
                  rel(p)+' 嵌入文件、批注或人员记录')
            buf = z.read(name)
            if '/media/' in name or name.startswith('docProps/thumbnail.'):
                if name.lower().endswith(('.png','.jpg','.jpeg','.gif','.bmp','.tif','.tiff','.webp')):
                    with Image.open(io.BytesIO(buf)) as im:
                        exif = im.getexif()
                        check(not any(exif.get(k) for k in (34853,315,42033)), rel(p)+' EXIF')
                    with Image.open(io.BytesIO(buf)) as im:
                        im.verify()
                    counts['images'] += 1
                if '/media/' in name:
                    media.add(name)
                continue
            if not name.endswith(('.xml','.rels')):
                continue
            xml = ET.fromstring(buf)
            if name.endswith('.rels'):
                base = posixpath.dirname(posixpath.dirname(name))
                for item in xml:
                    target = item.get('Target','')
                    if item.get('TargetMode') == 'External':
                        check(urlsplit(target).scheme in ('https','http','mailto'), rel(p)+' 外部关系')
                        meta.append(unquote(target))
                    else:
                        dest = posixpath.normpath(posixpath.join(base, unquote(target.split('#')[0]))).lstrip('/')
                        check(dest in entries, rel(p)+' 缺少部件 '+dest)
                        if item.get('Type','').endswith('/image'):
                            referenced.add(dest)
                    counts['relations'] += 1
            elif name.startswith('docProps/'):
                meta.extend(xml.itertext())
            elif name.startswith(('word/','ppt/','xl/')):
                for el in xml.iter():
                    kind = el.tag.split('}')[-1]
                    if kind == 'p':
                        chunks.append(''.join(x.text or '' for x in el.iter() if x.tag.split('}')[-1] == 't'))
                    if kind in ('si','instrText','delText','f','t','text'):
                        meta.extend(el.itertext())
                    meta.extend(v for k,v in el.attrib.items() if k.split('}')[-1] in ('author','descr','title','name'))
        images[p] = {digest(z.read(m)) for m in media & referenced}
        check(media <= referenced, rel(p)+' 未引用的媒体')
    scan(p, '\n'.join(meta), prose=p.suffix!='.xlsx')
    if p.suffix == '.docx':
        doc = Document(p)
        check(doc.paragraphs and doc.sections, rel(p))
    elif p.suffix == '.pptx':
        slides = Presentation(p).slides
        expected_pages = 24 if 'ICT' in p.name else (20 if '院赛空地协同备查版' in p.name else 17)\n        check(len(slides) == expected_pages, rel(p)+' 页数')
        for s in slides:
            check(len(s.shapes)>0, rel(p)+' 空页')
            if 'ICT' not in p.name:
                check(s.has_notes_slide and 'github.com' in s.notes_slide.notes_text_frame.text, rel(p)+' 讲者证据')
    else:
        workbook = load_workbook(p)
        cache = load_workbook(p, data_only=True)
        books[p] = workbook, cache
        for s in workbook:
            check(s.sheet_state=='visible' and not any(d.hidden for d in s.row_dimensions.values())
                  and not any(d.hidden for d in s.column_dimensions.values()), rel(p)+' 隐藏内容')
            for row in s:
                for cell in row:
                    val = cache[s.title][cell.coordinate]
                    check(cell.data_type!='e' and val.data_type!='e', rel(p)+' '+cell.coordinate)
                    if cell.data_type=='f':
                        counts['formula'] += 1
                        check(isinstance(val.value,(int,float)) and math.isfinite(val.value), rel(p)+' 公式缓存 '+cell.coordinate)
                        chunks.append(cell.value)
                    if val.value is not None:
                        chunks.append(str(val.value))
    return '\n'.join(chunks)

def parse(p):
    suffix = p.suffix
    counts[suffix] += 1
    if suffix in ('.docx','.xlsx','.pptx'):
        t = office(p)
    elif suffix=='.pdf':
        pdf = PdfReader(p, strict=True)
        check(len(pdf.pages)==13 and not pdf.metadata.author, rel(p)+' 页数或作者')
        t = '\n'.join(q.extract_text() for q in pdf.pages)
        check(not pdf.attachments, rel(p)+' 附件')
        scan(p, str(pdf.metadata))
        check(sum(len(q.images) for q in pdf.pages)>=5, rel(p)+' 图片')
    else:
        t = p.read_text(encoding='utf-8-sig')
        if suffix=='.csv':
            rows = list(csv.reader(io.StringIO(t),strict=True))
            csvs[p] = rows
            check(rows and len(set(map(len,rows)))==1, rel(p)+' 列宽')
            check(not any(re.match(r'^\s*[=@]', v) for row in rows for v in row), rel(p)+' CSV 公式')
        if suffix=='.md':
            for href in re.findall(r'\]\(([^)]+)\)',t):
                url = urlsplit(href)
                if not url.scheme and url.path:
                    check((p.parent / unquote(url.path)).exists(), rel(p)+' 失效链接 '+url.path)
    scan(p,t,prose=suffix!='.py')
    texts[p] = compact(t)

def require(p, *values):
    for value in values:
        check(compact(value) in texts[p], rel(p)+' 缺少 '+value)

def check_replay(data):
    runs = data['runs']
    check(data['scope']=='TEST_ONLY' and data['source_bits']['SOIL']==4, '回放范围')
    check(set(runs)=={'N0001557','N0001559','N0001560','N0001561'}, '回放场次')
    keys = {f'{mode}_{phase}ms' for mode in ('firmware_mps2','six_face_offline')
            for phase in (0,25,50,75)}
    for row in csvs[get(9,'12*.csv')][1:]:
        run = row[0]
        record = runs[run]
        pwm = record['rain_pwm']
        check(row[1]==(f'{pwm}%' if pwm else '无雨') and
              record['ain0_masked_in_replay']==(run=='N0001561'), run+' 档位或缺测处理')
        check(set(record['cases'])==keys, run+' 相位与输入组合')
        cases = record['cases'].values()
        for ch,angle in zip(('TOP','TOE'),row[2:4]):
            peak = max(case['peak_relative_tilt'][ch]['degrees'] for case in cases)
            check(f'{peak:.2f}°'==angle, run+' '+ch+' 峰值')
        times = {'LED': [], 'BUZZER': []}
        for case in cases:
            counts['samples'] += case['samples']
            counts['cases'] += 1
            check(case['imu_alarm_ticks']=={'TOP':0,'TOE':0}, run+' IMU 告警')
            for state in times:
                found = [t for t in case['output_transitions'] if t['state']==state]
                check(bool(found)==bool(pwm) and all(t['sources']==4 for t in found),
                      run+' '+state+' 触发来源')
                if found:
                    times[state].append(found[0]['time_ms']/1000)
        for state,idx in [('LED',7),('BUZZER',9)]:
            values = times[state]
            span = f'{min(values):.3f}–{max(values):.3f}' if values else '未触发'
            check(span==row[idx], run+' 首次 '+state)
    check((counts['cases'],counts['samples'])==(32,38402), '回放组合与时点数')

def check_cloud(status, evidence):
    flags = ['rds_dcs_provisioning','ecs_candidate','cloud_showcase_release']
    check(status['scope']=='MOCK / TEST_ONLY only' and status['codearts_agent_run']=='verified'
          and all(status[k]=='pending' for k in flags), '云服务状态')
    verify = status['codearts_verification']
    check(verify['date']=='2026-12-15' and verify['cli_version']=='26.12.5' and
          verify['revision']=='e5f5b270dfd436821722245761b74a2bf979c6ce' and
          verify['evidence']==evidence, '码道实测版本与证据')
    check(verify['zhishao-cloud-services']=={
        'commands':['doctor','validate'], 'mode':'terraform_mock',
        'passed':4, 'failed':0, 'provisioned_resources':0}, '码道云服务模拟')
    check(verify['zhishao-cloud-deploy']=={
        'commands':['doctor','status'], 'mode':'public_https_read_only', 'published':False,
        'http_status':{'/':200,'/api/v1/health':200,'/assets/zhishao-cloud/index.html':404}},
        '码道部署只读检查')
    require(ROOT/'PROJECT_FACTS.md',*flags,'pending','codearts_agent_run=verified')

def spreadsheets(git):
    sheet = books[get(2,'*.xlsx')][0].active
    check(sheet.dimensions=='A1:AA7' and len(sheet.merged_cells.ranges)==20 and sheet.data_validations.count==2, '汇总表结构')
    for addr,v in {'C3':'智哨防灾——基于昇腾与边缘计算的地质灾害多模态早期预警系统','D3':'科技发明制作A类','E3':'B 信息技术','F3':'集体','AA3':'本科作品'}.items():
        check(sheet[addr].value==v, '汇总表 '+addr)
    for row in range(3,8):
        for col in [*range(7,24),25,26]:
            check(sheet.cell(row,col).value is None, '汇总表应留空 '+sheet.cell(row,col).coordinate)
    check('待实拍' in sheet['X3'].value, '汇总表视频状态')
    w,b = books[get(11,'*.xlsx')]
    overview, detail, shared, ref = b.worksheets
    sums = [0.,0.,0.]
    for i in range(6,41):
        group = 0 if i<=21 else 1 if i<=31 else 2
        check(detail[f'A{i}'].value==('A','B1','B2')[group], f'BOM 组别 {i}')
        subtotal = round(detail[f'D{i}'].value*detail[f'F{i}'].value+detail[f'G{i}'].value,2)
        check(w.worksheets[1][f'H{i}'].data_type=='f' and subtotal==round(detail[f'H{i}'].value,2), f'BOM 行 {i}')
        sums[group] += subtotal
    check(list(map(lambda n: round(n,2), sums))==[633.40,233.71,150.84], 'BOM 分组')
    for j,(qty,v) in enumerate([(16,633.4),(10,233.71),(9,150.84),(19,384.55),(35,1017.95)],7):
        check(overview[f'C{j}'].value==qty and round(overview[f'D{j}'].value,2)==v and math.isclose(overview[f'E{j}'].value,v/1017.95), f'成本表概览 {j}')
    check(round(shared['B6'].value,2)==633.4 and math.isclose(ref['G12'].value,3*ref['G6'].value+ref['G7'].value), '跨页与参考报价')
    evid,src = books[get(5,'*.xlsx')][0].worksheets
    check(evid.max_row==45 and src.max_row==89, '台账行数')
    for i in range(1,39):
        row = evid[i+7]
        check(row[0].value==f'E{i:02}' and row[6].value, f'E{i} 编号或来源')
        if i>=17:
            check(re.search('L[0-3]',row[2].value) and REV[:7] in row[7].value,f'E{i} 复核与版本')
    for i in range(1,85):
        ident,path,kind,h,url,date = [x.value for x in src[i+5]]
        ref = REV if i>=37 else OLD
        typ = 'tree' if kind=='Git tree SHA-1' else 'blob'
        check(ident==f'S{i:02}' and unquote(url)==f'https://github.com/Mason1035/ict-2026/{typ}/{ref}/{path}', f'S{i} 路径')
        check(src[f'E{i+5}'].hyperlink and src[f'E{i+5}'].hyperlink.target==url, f'S{i} 超链接')
        check(re.fullmatch('[0-9a-f]{40}' if typ=='tree' else '[0-9a-f]{64}',h),f'S{i} 指纹格式')
        if git:
            obj = ref+':'+path
            cmd = ['rev-parse','--verify',obj] if typ=='tree' else ['cat-file','blob',obj]
            buf = subprocess.check_output(['git','--no-lazy-fetch','-C',str(ROOT.parent),*cmd])
            check((buf.decode().strip() if typ=='tree' else digest(buf))==h, ident+' 指纹不符')
            if i==37:
                prices = re.findall(r'(?m)^\|\s*\d+\s*\|[^|\n]*\|[^|\n]*\|\s*(\d+\.\d\d)\s*\|',buf.decode('utf-8-sig'))
                check(list(map(float,prices))==[round(detail[f'H{j}'].value,2) for j in range(6,41)],'35 项实付原表')
            if path.endswith('/verification.json'):
                record = json.loads(buf.decode('utf-8-sig'))
                first = record['first_pairing']
                payload = first['first_cloud_confirmed_sample']['payload']
                check(record['gateway_version']=='3.1.1' and first['original_database_sha256_verified_after_restore'] and
                      (payload['boot_id'],payload['seq'])==(114,360),'配对原始记录')
                replay = record['offline_replay']
                pending,drained = replay['gateway_during_block'],replay['gateway_after_drain']
                check([(d['Pending'],d['Confirmed'],d['Rejected']) for d in (pending,drained)]==
                      [(12,10368,0),(0,10380,0)], '补传快照')
                seq = sorted((v['ordinal'],v['payload']['boot_id'],v['payload']['seq'])
                             for v in replay['identical_pending_and_cloud_confirmed_records'])
                check(seq==[(10369+j,114,941+j) for j in range(12)],'补传逐条匹配')
            if path=='project_status.json':
                status = json.loads(buf.decode('utf-8-sig'))['huaweicloud_showcase']
                check_cloud(status,src['B76'].value)
            if path.endswith('NODE01_SANDBOX_REPLAY_2026-12-15.json'):
                check_replay(json.loads(buf))
            if path.endswith('2026-12-15-codearts/SHA256SUMS'):
                expected = sorted(src[f'D{j}'].value+'  '+posixpath.basename(src[f'B{j}'].value)
                                  for j in range(78,84))
                check(sorted(buf.decode().splitlines())==expected, '码道六张截图与原清单')
            if path.endswith('NODE01_SANDBOX_SOIL_IMU_TEST_ONLY.md'):
                raw = buf.decode('utf-8-sig')
                for row in csvs[get(9,'12*.csv')][1:]:
                    run,pwm,top,toe = row[:4]
                    times = ' | '.join(row[7:11]).replace('–',' 至 ')
                    check(f'| {run} {pwm} | {times} |' in raw, run+' 两版时间对照')
                    check(f'| {run} {pwm} | {top} | {toe} |' in raw, run+' 原始角度')
            counts['git'] += 1
    pins = {src[f'B{j}'].value:src[f'D{j}'].value for j in range(42,90)}
    records = csvs[get(10,'12*.csv')][1:]
    catalog = [row for row in csvs[get(10,'case_catalog.csv')][1:] if row[0].startswith('D')]
    check([row[0] for row in records]==[f'D{i:02}' for i in range(1,12)],'验收记录编号')
    check([[row[0],row[2],row[3],row[6]] for row in records]==
          [[row[0],row[3],row[5],row[6]] for row in catalog], '验收记录与用例目录')
    for ident,_,_,_,_,version,path,h in records:
        check(version==REV[:7] and pins.get(path)==h, ident+' 来源版本与指纹')
    lab = csvs[get(9,'12*.csv')][1:]
    check([row[0] for row in lab]==['N0001557','N0001559','N0001560','N0001561'],'沙盘索引编号')
    for row in lab:
        check(row[5:7]==['+15 / +55','+20 / +50'] and
              row[12:]==[REV[:7],records[4][6],records[8][6]], row[0]+' 门槛与来源')
    check([r[10] for r in lab]==['不适用','0.5','6.4–6.5','14.0'] and
          [r[11] for r in lab]==['不适用','不变','推迟 0.4–0.5 秒','不变'], '同组时间差')
    if git:
        repo = set(subprocess.check_output(['git','--no-lazy-fetch','-C',str(ROOT.parent),'ls-tree','-r','-t','--name-only','-z',REV]).decode().split('\0'))
        urls = set()
        for p in ROOT.rglob('*.md'):
            pattern = r'https://github.com/Mason1035/ict-2026/(?:tree|blob)/'+REV+r'/([^\s)#\]]+)'
            urls.update(unquote(v).rstrip('，。；.、/|') for v in re.findall(pattern,p.read_text(encoding='utf-8-sig')))
        for path in urls:
            check(path in repo, '无效固定链接 '+path)
        counts['pinned_paths'] = len(urls)
    for p in (get(3,'*.docx'),get(13,'13*.pptx')):
        check({src[f'D{j+5}'].value for j in range(38,43)}<=images[p], rel(p)+' 五张图原始哈希')

def crosscheck():
    app,spec,pdf,study,slides = get(1,'*.docx'),get(3,'*.docx'),get(3,'*.pdf'),get(4,'*.docx'),get(13,'13*.pptx')
    facts,progress = ROOT/'PROJECT_FACTS.md',ROOT/'PROGRESS.md'
    base = ('2026-12-15',REV[:7])
    for p in texts:
        if p.suffix in ('.docx','.pdf','.md','.xlsx','.pptx') and 'ICT' not in p.name and p!=get(2,'*.xlsx'):
            require(p,*base)
    require(app,'☑ A. 实验室阶段','A2','B3','D 第一指导教师','本人填写','E 参赛作品打印处','专业全称20XX级')
    form = Document(app)
    check(all('待' in form.tables[1].cell(i,1).text for i in (1,3,4,6,7,8)), 'A2 待填字段')
    check(all('待' in cell.text or '填写' in cell.text or not cell.text.strip()
              for i in (2,3,11,12) for row in form.tables[i].rows[1:] for cell in row.cells[1:]),
          'A2 成员与 D 表须留空或保留填报提示')
    check(all(not row.cells[-1].text.strip() for row in form.tables[12].rows[1:]), 'D 表意见必须空白')
    check(all('第一指导教师填写' in row.cells[-1].text for row in form.tables[11].rows[1:]), 'D 表待填')
    cost = ('633.4','233.71','150.84','384.55','1017.95')
    events = ('53.97','96','18567','10368','10380','1.7','0.8')
    runs = ('1.392','38402','2.17')
    for p in (facts,app,spec,pdf,study,slides,get(5,'*.xlsx'),get(11,'*.xlsx'),get(11,'*.docx'),get(11,'11*.md'),get(13,'讲稿*.md')):
        require(p,*cost)
    for p in (app,spec,pdf,study,slides,facts,progress,get(5,'*.xlsx'),get(9,'*.docx'),get(10,'*.docx'),get(10,'12*.csv'),get(13,'讲稿*.md'),get(15,'*.docx')):
        require(p,*events,'12条')
        require(p,*runs)
    for p in (facts,app,spec,pdf,study,slides,get(5,'*.xlsx'),get(9,'*.docx'),get(10,'*.docx'),get(13,'讲稿*.md')):
        require(p,'1.392L/min','53.97MB','CSV','0.8ms')
        check(re.search(r'1\.7(?:s|秒)',texts[p]),rel(p)+' 撤灯单位')
    for p in (app,spec,pdf,study,slides,facts,progress,get(5,'*.xlsx'),get(9,'*.docx'),
              get(10,'*.docx'),get(13,'讲稿*.md'),get(15,'*.docx')):
        require(p,'码道','404','6.4–6.5','14.0','3.82')
    for p,s in texts.items():
        if 'ICT' in p.name or p.suffix=='.py':
            continue
        for pattern,expected in [
            (r'(?<![\d.])(\d+\.\d+)L/min',1.392),
            (r'(?<![\d.])(\d+\.\d+)MB.{0,16}CSV',53.97),
            (r'(?<![\d.])(\d{3,4}\.\d{2})元', {633.40,233.71,150.84,384.55,1017.95,202.29,115.00}),
            (r'(?<![\d.])(\d+)个判定时点',38402),
            (r'(?<![\d.])(\d+)个CSV',96)
        ]:
            allowed = expected if isinstance(expected,set) else {expected}
            check(all(float(v) in allowed for v in re.findall(pattern,s)),rel(p)+' 复核单位 '+pattern[-7:])
    for p in (facts,spec,pdf,study,slides):
        require(p,'+20','+50','AIN0','calibration_version','SQLite','V2','二期')
    for key in ('model_version','formal_dataset_version','calibration_version','vision_score'):
        require(facts,key+'=null')
    for key in ('real_world_validated','formal_training_ready','calibrated'):
        require(facts,key+'=false')
    for p in (progress,get(16,'16*.md'),get(16,'*.docx'),get(16,'*跟进表.csv')):
        require(p,'2026-12-13 12:00','2027-01-22 17:00','以学院最终正式通知为准')
    gaps = csvs[get(16,'*跟进表.csv')]
    check([r[0] for r in gaps[1:]]==[f'G{i:02d}' for i in range(1,19)],'G01–G18')
    check(all(not v for row in csvs[get(16,'*基础*.csv')][1:] for v in row),'基础信息表必须全空')
    check(len(csvs[get(10,'12*.csv')])==12 and len(csvs[get(9,'12*.csv')])==5,'实测索引')
    timeline = json.loads(get(14,'*.json').read_text(encoding='utf-8-sig'))
    shots = timeline['shots']
    check(timeline['duration_s']==120 and timeline['status']=='待实拍' and [i['duration_s'] for i in shots]==[15,15,25,30,20,15],'分镜')
    seconds = 0
    expected = []
    def clock(n):
        return f'00:{n//60:02d}:{n%60:02d},000'
    for j,s in enumerate(shots,1):
        check(s['scene']==j and s['start_s']==seconds and s['end_s']==seconds+s['duration_s'],f'镜头 {j}')
        for line in s['narration']:
            expected.append(f'{len(expected)+1}\n{clock(seconds)} --> {clock(seconds+5)}\n{line}')
            seconds += 5
    check(seconds==120 and '\n\n'.join(expected)==get(14,'*.srt').read_text(encoding='utf-8-sig').strip(),'字幕与分镜')
    check(10380-10368==952-941+1==12 and math.isclose((5262-4566)*2/1000,1.392),'试验算术')

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--git',action='store_true',help='离线复核指定 Git 提交的 84 个来源，须具备新旧对象')
    args = ap.parse_args()
    paths = sorted(p for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p!=MANIFEST)
    for p in paths:
        check(p.suffix in {'.csv','.json','.md','.py','.srt','.pdf','.docx','.pptx','.xlsx'}
              or p.name=='.gitattributes', rel(p)+' 未预期的文件类型')
        scan(p, rel(p), prose=False)
        parse(p)
    crosscheck()
    spreadsheets(args.git)
    expected = [digest(p.read_bytes())+'  '+rel(p) for p in paths]
    recorded = MANIFEST.read_text(encoding='utf-8-sig').splitlines()
    check(sorted(recorded)==sorted(expected),'SHA256SUMS.txt 与全部文件不符')
    print(f'{len(paths)} files + manifest. {dict(counts)}')
    for msg in dict.fromkeys(failures):
        print('FAIL',msg)
    if failures:
        return 1
    print('PASS 公开版文件结构、公式缓存、图像、关键数字、报送字段与隐私模式核查。')
    print('文本规则不能判断所有图像和语义。人工复核签章、隐私和正式通知。')
    return 0

if __name__=='__main__':
    sys.exit(main())
