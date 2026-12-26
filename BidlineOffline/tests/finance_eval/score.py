"""Score requested numeric values. Interpretation and source use always need separate review."""
import argparse, json, math
from pathlib import Path

KEY=Path(__file__).with_name('evaluation_key.jsonl')

def grade(answers):
    key={x['id']:x for x in (json.loads(s) for s in KEY.read_text(encoding='utf8').splitlines())}
    given={}
    for row in answers:
        id=row['id']
        if id not in key or id in given:raise ValueError('Unknown or duplicate ID '+str(id))
        given[id]=row
    result={'numeric_fields':0,'numeric_fields_correct':0,'numeric_questions':0,'all_requested_numbers_correct':0,
            'requires_text_and_source_review':list(key),'missing_responses':[],'incomplete_or_incorrect_fields':{}}
    for id,question in key.items():
        row=given.get(id,{})
        if not row.get('answer','').strip():result['missing_responses'].append(id)
        bad=[]
        targets=question['expected']
        if targets:result['numeric_questions']+=1
        for target in targets:
            result['numeric_fields']+=1
            name=target['metric']
            observed=row.get('metrics',{}).get(name,{})
            v=observed.get('value')
            if (type(v) in (float,int) and math.isfinite(v) and observed.get('unit')==target['unit']
                and abs(v-target['value'])<=target['absolute_tolerance']):
                result['numeric_fields_correct']+=1
            else:bad.append(name)
        if bad:result['incomplete_or_incorrect_fields'][id]=bad
        elif targets:result['all_requested_numbers_correct']+=1
    return result

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('responses',type=Path)
    a=ap.parse_args()
    print(json.dumps(grade([json.loads(s) for s in a.responses.read_text(encoding='utf8').splitlines() if s.strip()]),indent=2))

