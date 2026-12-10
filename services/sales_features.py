"""Point-in-time customer features and descriptive analytics."""
import pandas as pd
from scipy.stats import mannwhitneyu
from itertools import combinations
from collections import Counter

def features(orders, as_of):
    frame=pd.DataFrame(orders).copy(); cutoff=pd.Timestamp(as_of)
    frame['ordered_at']=pd.to_datetime(frame['ordered_at']); frame=frame[frame.ordered_at<cutoff]
    result=frame.groupby('customer_id').agg(frequency=('ordered_at','size'),monetary=('revenue','sum'),last=('ordered_at','max'))
    result['recency']=(cutoff-result.pop('last')).dt.days
    for col in ('frequency','monetary','recency'):
        result[col+'_score']=(result[col].rank(pct=True,ascending=col!='recency')*5).apply(lambda x:max(1,min(5,int(x+0.999999))))
    result['segment']=result.apply(lambda r:'champion' if r.recency_score>=4 and r.frequency_score>=4 else 'at_risk' if r.recency_score<=2 else 'regular',axis=1)
    return result.reset_index()
def basket_affinity(baskets):
    counts=Counter(pair for basket in baskets for pair in combinations(sorted(set(basket)),2)); n=len(baskets)
    return [{'pair':pair,'support':count/n} for pair,count in counts.most_common()] if n else []
def seasonality(orders):
    f=pd.DataFrame(orders); return f.groupby(pd.to_datetime(f.ordered_at).dt.month).revenue.sum().to_dict()
def compare_samples(a,b):
    if not len(a) or not len(b): raise ValueError('Both samples required')
    stat,p=mannwhitneyu(a,b,alternative='two-sided'); return {'statistic':float(stat),'p_value':float(p)}
