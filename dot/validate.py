"""Validate and preview Dot data. Never modifies the production feed."""
import argparse, copy, datetime as dt, json, re
from pathlib import Path
from urllib.parse import urlparse

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def date(value, year):
    need(dt.date.fromisoformat(value).year == year, 'wrong date edition')

def source(url, slug, year):
    p = urlparse(url)
    need(p.scheme == 'https' and p.hostname in ('www.procyclingstats.com','procyclingstats.com')
         and re.match(r'^/race/'+re.escape(slug)+r'(?:/'+str(year)+r'(?=/|$)|-'+str(year)+r'(?=-|/|$))', p.path), 'wrong PCS source')

def build(base, mappings, observations):
    year = base['season']
    need(base['schema_version']==1 and year==2027, 'unsupported baseline')
    ids = {r['id']:r for r in base['races']}
    registry = {r['key']:r for r in mappings}
    need(len(ids)==len(base['races'])==len(registry)==30 and
         {r['key'] for r in ids.values()}==set(registry), 'scope mismatch')
    need(observations['season']==year and observations['schema_version']==1,'wrong observation edition')
    out = copy.deepcopy(base)
    output = {r['id']:r for r in out['races']}
    seen = set()
    for o in observations['races']:
        rid = o['id']
        need(rid in ids and rid not in seen,'unknown or duplicate race')
        seen.add(rid)
        r = output[rid]
        m = registry[r['key']]
        need(o['year']==year and m['id']==rid,'incorrect race edition')
        previous = r.get('pcs_observation',{})
        s = o.get('startlist')
        if s:
            source(s['source'],m['pcs_slug'],year)
            need(s['status'] in ('preliminary','published'),'unrecognized roster status')
            need(s.get('page_heading') and str(year) in s['page_heading'],'missing page year evidence')
            need(s.get('checked_at'),'missing check time')
            need(('preliminary' in s['page_heading'].lower()) == (s['status']=='preliminary'),'heading/status mismatch')
            teams = s['teams']; flat=[]; keys=set(); teamnames=set()
            for team in teams:
                name=team['name'].strip()
                need(name and name not in teamnames,'bad team name')
                teamnames.add(name)
                for rider in team['riders']:
                    n=rider['name'].strip()
                    identity=rider.get('pcs_id') or n.casefold()
                    need(n and identity not in keys,'duplicate or empty rider')
                    keys.add(identity)
                    flat.append({**rider,'name':n,'team':name})
            need(len(flat)==s['count'] and len(flat)>0,'roster count mismatch')
            need(s['status']!='published' or (len(flat)>=10 and len(teams)>=2),'incomplete published roster')
            # Preliminary never becomes a draft-ready list. No replacement of published baseline.
            if not previous.get('startlist') or previous['startlist']['status']!='published' or s['status']=='published':
                previous['startlist']=s
            if s['status']=='published' and r['startlist']['status']!='published':
                r.update(startlist={**r['startlist'],'status':'published','edition_year':year,'count':len(flat),
                    'riders':flat,'checked_at':s['checked_at'],'warning':None},
                    startlist_availability='published',startlist_source=s['source'])
        cal=o.get('calendar')
        if cal:
            source(cal['source'],m['pcs_slug'],year)
            date(cal['start_date'],year); date(cal['end_date'],year)
            need(cal['start_date']<=cal['end_date'],'date range reversed')
            stage_dates=set(); stage_numbers=set()
            for stage in cal.get('stages',[]):
                date(stage['date'],year)
                need(cal['start_date']<=stage['date']<=cal['end_date'] and
                    stage['number'] not in stage_numbers and stage['date'] not in stage_dates,'invalid stages')
                stage_numbers.add(stage['number']); stage_dates.add(stage['date'])
            previous['calendar']=cal # PCS-reported dates; no overriding official dates.
        results=o.get('results',[])
        bykind={ (x['kind'],x.get('stage')):x for x in previous.get('results',[]) }
        for res in results:
            source(res['source'],m['pcs_slug'],year)
            need(res['kind'] in ('one_day','stage','gc'),'invalid result kind')
            need((res['kind']=='stage') == (type(res.get('stage')) is int and res['stage']>0),'stage key mismatch')
            need((r['type'] in ('stage_race','grand_tour')) == (res['kind'] in ('stage','gc')),'race type mismatch')
            need(res['status'] in ('provisional','final'),'invalid result status')
            rows=res['rows']; ranks=[]; riders=set()
            for row in rows:
                identity=row.get('pcs_id') or row['name'].strip().casefold()
                need(identity and identity not in riders,'duplicate result rider')
                riders.add(identity)
                if type(row.get('rank')) is int:
                    need(row['rank']>0,'invalid rank'); ranks.append(row['rank'])
                else:
                    need(row.get('status') in ('DNS','DNF','DSQ','OTL'),'unranked result without status')
            need(len(rows)==res['count'] and ranks and ranks[0]==1 and ranks==sorted(set(ranks)),'result count/order mismatch')
            key=(res['kind'],res.get('stage'))
            if bykind.get(key,{}).get('status')!='final' or res['status']=='final':
                bykind[key]=res
        if bykind: previous['results']=list(bykind.values())
        r['pcs_observation']=previous
    out['summary']['verified_startlists']=sum(r['startlist']['status']=='published' for r in out['races'])
    out['dot_preview']=True
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--base',default='data/peloton-feed.json')
    p.add_argument('--mapping',default='dot/road-mappings.json')
    p.add_argument('--observations',default='dot/data/observations.json')
    p.add_argument('--output',default='dot/data/peloton-preview.json')
    a=p.parse_args()
    def read(p): return json.loads(Path(p).read_text(encoding='utf-8'))
    result=build(read(a.base),read(a.mapping),read(a.observations))
    need(Path(a.output).resolve()!=Path(a.base).resolve(),'refuse baseline overwrite')
    need(Path(a.output).resolve().parent==Path('dot/data').resolve(),'output restricted to dot/data')
    tmp=Path(a.output+'.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    tmp.replace(a.output)
    print('Validated', len(result['races']), 'race records; preview only')

