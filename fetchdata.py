import json,re,time,unicodedata,urllib.request
from html.parser import HTMLParser
from datetime import datetime,timezone,timedelta

class Tables(HTMLParser):
    def __init__(self):
        super().__init__();self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,t,a):
        if t=='tr':self.row=[]
        if t in('td','th') and self.row is not None:self.cell=''
    def handle_data(self,d):
        if self.cell is not None:self.cell+=d
    def handle_endtag(self,t):
        if t in('td','th') and self.cell is not None:
            self.row.append(' '.join(self.cell.split()));self.cell=None
        if t=='tr' and self.row:
            self.rows.append(self.row);self.row=None

def get(url):
    last=None
    for i in range(2): # 503等の一時的な失敗は待って再試行
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (personal lottery stats)'})
            with urllib.request.urlopen(req,timeout=10) as r:
                html=r.read().decode('utf-8','ignore')
            p=Tables();p.feed(html);return p.rows
        except Exception as e:
            last=e;time.sleep(2)
    raise last

def parse(rows,kind,key=''):
    out=[]
    for c in rows:
        if len(c)<3:continue
        m=re.fullmatch(r'第(\d+)回',c[0])
        if not m or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',c[1]):continue
        no,date=int(m.group(1)),c[1]
        if kind=='numbers':
            s=c[2].strip()
            if not s.isdigit():continue
            out.append({'no':no,'date':date,'nums':[int(x) for x in s],'bonus':[]})
        else:
            parts=c[2].split('ボーナス')
            nums=[int(x) for x in re.findall(r'\d+',parts[0])]
            bonus=[int(x) for x in re.findall(r'\d+',parts[1])] if len(parts)>1 else []
            d={'no':no,'date':date,'nums':nums,'bonus':bonus}
            # kuji-data: 回別/抽せん日/本数字/1等/1等口数/キャリーオーバー/販売実績額
            if key in ('loto6','loto7') and len(c)>5:
                amt=re.sub(r'[^0-9]','',unicodedata.normalize('NFKC',c[5]))
                d['carryover']=int(amt) if amt else 0
            out.append(d)
    return out

GAMES={
 'numbers3':('numbers',1994,lambda y:f'https://hakuei19.github.io/note-portal/data/numbers3/{y}/'),
 'numbers4':('numbers',1994,lambda y:f'https://hakuei19.github.io/note-portal/data/numbers4/{y}/'),
 'loto6':('loto',2000,lambda y:f'https://kuji-data.com/loto6/archive/{y}.html'),
 'loto7':('loto',2013,lambda y:f'https://kuji-data.com/loto7/archive/{y}.html'),
 'miniloto':('loto',1999,lambda y:f'https://kuji-data.com/miniloto/archive/{y}.html'),
 'bingo5':('loto',2017,lambda y:f'https://kuji-data.com/bingo5/archive/{y}.html'),
}
TIERS={
 'numbers3':['ストレート','ボックス','セット（ストレート）','セット（ボックス）','ミニ'],
 'numbers4':['ストレート','ボックス','セット（ストレート）','セット（ボックス）'],
 'loto6':['1等','2等','3等','4等','5等'],
 'loto7':['1等','2等','3等','4等','5等','6等'],
 'miniloto':['1等','2等','3等','4等'],
}
def parse_prizes(rows,tiers):
    out={};cur=None
    alias={'セット・ストレート':'セット（ストレート）','セット・ボックス':'セット（ボックス）'}
    for c in rows:
        c=[unicodedata.normalize('NFKC',x).strip() for x in c]
        m=re.fullmatch(r'No\.(\d+)',c[0]) if c else None
        if m:cur=m.group(1);continue
        if cur and len(c)>=3 and c[0] in tiers+list(alias):
            nums=re.findall(r'[\d,]+',c[-1])
            if nums:out.setdefault(cur,{})[alias.get(c[0],c[0])]=int(nums[-1].replace(',',''))
            continue
        if len(c)>=3 and c[0].isdigit() and re.fullmatch(r'\d{4}[/-]\d{2}[/-]\d{2}',c[1]):
            vals={};cells=c[3:]
            if len(cells)>=2*len(tiers) and all(re.fullmatch(r'[\d,]+',x) for x in cells[:2*len(tiers)]):
                for i,tier in enumerate(tiers):vals[tier]=int(cells[2*i+1].replace(',',''))
            else:
                for tier,cell in zip(tiers,cells):
                    nums=re.findall(r'[\d,]+',cell)
                    if len(nums)>=2:vals[tier]=int(nums[-1].replace(',',''))
            if vals:out[c[0]]=vals
    return out

year=datetime.now(timezone(timedelta(hours=9))).year
try:old=json.load(open('data.json'))
except Exception:old={}
old_games=old.get('games',{})
data={}
for key,(kind,start,url) in GAMES.items():
    found={d['no']:d for d in old_games.get(key,[])}
    old_years={int(d['date'][:4]) for d in found.values()}
    for y in range(start,year+1):
        if y<year and y in old_years:continue # 過去年は保存済み分を使う（速い・消えない）
        try:
            for d in parse(get(url(y)),kind,key):found[d['no']]=d
            print(key,y,'ok',len(found))
        except Exception as e:
            print(key,y,'NG',e)
            kept=0
            for d in old_games.get(key,[]):
                if d['date'].startswith(str(y)) and d['no'] not in found:
                    found[d['no']]=d;kept+=1
            if kept:print(key,y,'kept from old data.json',kept)
        time.sleep(0.4)
    arr=[found[k] for k in sorted(found)]
    missing=[i for i in range(1,arr[-1]['no']+1) if i not in found] if arr else []
    print(key,'total',len(arr),'latest',arr[-1] if arr else None,'missing',missing[:20],len(missing))
    data[key]=arr
prizes={}
try:prizes=json.load(open('data.json')).get('prizes',{})
except Exception:pass
for key,tiers in TIERS.items():
    try:
        rows=get(f'https://www.mk-mode.com/rails/loto/{key}');got=parse_prizes(rows,tiers)
        # 賞金ページにある最新回を、当選番号が未掲載なら補う
        need={'numbers3':3,'numbers4':4,'loto6':6,'loto7':7,'miniloto':5}[key]
        have={d['no'] for d in data.get(key,[])}
        for c in rows:
            c=[unicodedata.normalize('NFKC',x).strip() for x in c]
            if len(c)>=3 and c[0].isdigit() and re.fullmatch(r'\d{4}[/-]\d{2}[/-]\d{2}',c[1]) and int(c[0]) not in have:
                raw=re.findall(r'\d+',c[2])
                if key.startswith('numbers') and len(raw)==1 and len(raw[0])==need:
                    nums=[int(x) for x in raw[0]];bonus=[]
                elif not key.startswith('numbers') and len(raw)>=need:
                    nums=[int(x) for x in raw[:need]];bonus=[int(x) for x in raw[need:need+2]]
                else:continue
                data[key].append({'no':int(c[0]),'date':c[1].replace('/','-'),'nums':nums,'bonus':bonus})
                have.add(int(c[0]));print(key,'supplemented latest',c[0],nums)
        data[key].sort(key=lambda d:d['no'])
        if not got:print(key,'prize sample',rows[:8])
        prizes.setdefault(key,{}).update(got);print(key,'prizes',len(got),sorted(got)[-1:] if got else [])
    except Exception as e:print(key,'prize NG',e)
    time.sleep(0.4)
out={'prizes':prizes,'updated':datetime.now(timezone(timedelta(hours=9))).isoformat(),'games':data}
open('data.json','w').write(json.dumps(out,ensure_ascii=False,separators=(',',':')))
print('wrote data.json')
