"""Legitimate public US calendar alternatives. Parse dates, never project schedules."""
import datetime as dt
import re
from html import unescape
from html.parser import HTMLParser

FED='https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm'
BEA='https://www.bea.gov/news/schedule'

def text(value):return ' '.join(unescape(re.sub('<[^>]+>',' ',value)).split())

def parse_fed(raw,today=None):
    today=today or dt.date.today();html=raw.decode('utf-8','replace') if isinstance(raw,bytes) else raw;out=[]
    for section in re.finditer(r'(20\d\d) FOMC Meetings(.*?)(?=20\d\d FOMC Meetings|\Z)',html,re.S):
        for m in re.finditer(r'class="[^"]*fomc-meeting__month[^\"]*"[^>]*>(.*?)</div>.*?class="[^"]*fomc-meeting__date[^\"]*"[^>]*>(.*?)</div>',section[2],re.S):
            month=text(m[1]);days=re.findall(r'\d+',text(m[2]))
            if not days:continue
            try:day=dt.datetime.strptime(f'{section[1]} {month} {days[-1]}','%Y %B %d').date()
            except ValueError:continue
            if today<=day<=today+dt.timedelta(days=120):out.append({'date':day.isoformat(),'region':'US','title':'FOMC scheduled meeting — final day','time':'','url':FED,'source':'Federal Reserve official meeting calendar'})
    return out

class BEAParser(HTMLParser):
    def __init__(self):super().__init__();self.year=None;self.year_text='';self.in_year=False;self.row=None;self.cell=None;self.rows=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='th':self.in_year=True;self.year_text=''
        if tag=='tr':self.row=[]
        if tag=='td' and self.row is not None:self.cell=[]
    def handle_data(self,s):
        if self.in_year:self.year_text+=s
        if self.cell is not None:self.cell.append(s)
    def handle_endtag(self,tag):
        if tag=='th':
            m=re.fullmatch(r'Year (20\d\d)',self.year_text.strip())
            if m:self.year=int(m[1])
            self.in_year=False
        if tag=='td' and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        if tag=='tr' and self.row is not None:
            if len(self.row)>=2 and self.year:self.rows.append((self.year,self.row))
            self.row=None

def parse_bea(raw,today=None):
    today=today or dt.date.today();parser=BEAParser();parser.feed(raw.decode('utf-8','replace') if isinstance(raw,bytes) else raw);out=[]
    for year,row in parser.rows:
        m=re.match(r'([A-Za-z]+) (\d{1,2})\b',row[0])
        if not m:continue
        try:day=dt.datetime.strptime(f'{year} {m[1]} {m[2]}','%Y %B %d').date()
        except ValueError:continue
        time=re.search(r'\b(\d{1,2}:\d\d)\s*([ap]\.m\.|AM|PM)',row[0],re.I)
        clock=''
        if time:
            hour,minute=map(int,time[1].split(':'));hour=hour%12+(12 if time[2].lower().startswith('p') else 0);clock=f'{hour:02}:{minute:02} ET'
        if today<=day<=today+dt.timedelta(days=120):out.append({'date':day.isoformat(),'region':'US','title':row[-1],'time':clock,'url':BEA,'source':'BEA official release calendar'})
    return out
