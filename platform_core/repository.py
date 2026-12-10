"""Database access and allowlisted procedure calls."""
from sqlalchemy import select, text

from platform_core.database import territories, user_territories

PROCEDURES={'sp_dashboard_summary':2,'sp_revenue_trend':2,'sp_territory_performance':2,'sp_customer_purchase_pattern':3,'sp_win_back_candidates':3,'sp_refresh_customer_metrics':0,'sp_refresh_monthly_sales_summary':0}


def procedure_scopes(connection, user):
    role = user['role']
    if role == 'sales_rep':
        return [(0, user['id'])]
    if role == 'territory_manager':
        territory_ids = connection.execute(
            select(user_territories.c.territory_id)
            .where(user_territories.c.user_id == user['id'])
            .order_by(user_territories.c.territory_id),
        ).scalars()
    else:
        territory_ids = connection.execute(
            select(territories.c.id).order_by(territories.c.id),
        ).scalars()
    return [(territory_id, 0) for territory_id in territory_ids]


def procedure(connection,name,*args):
    if name not in PROCEDURES or len(args)!=PROCEDURES[name]: raise ValueError('Invalid procedure')
    result=connection.execute(text('CALL '+name+'('+','.join(':p'+str(i) for i in range(len(args)))+')'),{'p'+str(i):v for i,v in enumerate(args)})
    return [dict(r) for r in result.mappings()] if result.returns_rows else []
