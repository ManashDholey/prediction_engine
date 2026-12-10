"""Database access and allowlisted procedure calls."""
from sqlalchemy import text
from platform_core.database import engine
PROCEDURES={'sp_dashboard_summary':2,'sp_revenue_trend':2,'sp_territory_performance':2,'sp_customer_purchase_pattern':3,'sp_win_back_candidates':3,'sp_refresh_customer_metrics':0,'sp_refresh_monthly_sales_summary':0}
def procedure(connection,name,*args):
    if name not in PROCEDURES or len(args)!=PROCEDURES[name]: raise ValueError('Invalid procedure')
    result=connection.execute(text('CALL '+name+'('+','.join(':p'+str(i) for i in range(len(args)))+')'),{'p'+str(i):v for i,v in enumerate(args)})
    return [dict(r) for r in result.mappings()] if result.returns_rows else []
