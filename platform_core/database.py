import os

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    func,
)

metadata = MetaData()
def table(name,*cols):
    return Table(name,metadata,Column('id',Integer,primary_key=True),*cols,Column('created_at',DateTime,server_default=func.now(),nullable=False))
def fk(name,target): return Column(name,Integer,ForeignKey(target+'.id'),nullable=False,index=True)
def s(name,unique=False): return Column(name,String(255),nullable=False,unique=unique)
def money(name): return Column(name,Numeric(18,2),nullable=False)
roles=table('roles',s('name',True))
permissions=table('permissions',s('name',True))
users=table('users',s('email',True),s('password_hash'),fk('role_id','roles'))
role_permissions=table('role_permissions',fk('role_id','roles'),fk('permission_id','permissions'),UniqueConstraint('role_id','permission_id'))
refresh_tokens=table('refresh_tokens',fk('user_id','users'),s('token_hash',True),Column('expires_at',DateTime,nullable=False),Column('revoked_at',DateTime))
territories=table('territories',s('name',True))
user_territories=table('user_territories',fk('user_id','users'),fk('territory_id','territories'),UniqueConstraint('user_id','territory_id'))
customers=table('customers',s('name'),fk('territory_id','territories'),fk('sales_rep_id','users'))
product_categories=table('product_categories',s('name',True))
products=table('products',s('sku',True),s('name'),fk('category_id','product_categories'))
orders=table('orders',s('external_id',True),fk('customer_id','customers'),Column('ordered_at',DateTime,nullable=False,index=True))
order_items=table('order_items',fk('order_id','orders'),fk('product_id','products'),Column('quantity',Integer,nullable=False),money('unit_price'),UniqueConstraint('order_id','product_id'))
sales_activities=table('sales_activities',fk('customer_id','customers'),fk('user_id','users'),s('kind'),Column('notes',Text))
opportunities=table('opportunities',fk('customer_id','customers'),s('kind'),s('status'),money('estimated_value'),Column('score',Numeric(6,3)),Column('reasons',JSON))
data_sources=table('data_sources',s('name',True),s('kind'),Column('config',JSON))
ingestion_jobs=table('ingestion_jobs',fk('source_id','data_sources'),s('status'),Column('details',JSON))
ingestion_errors=table('ingestion_errors',fk('job_id','ingestion_jobs'),Column('row_number',Integer),Column('message',Text))
ml_models=table('ml_models',s('name'),s('algorithm'),Column('version',Integer,nullable=False),Column('metadata',JSON),s('artifact_path'),UniqueConstraint('name','version'))
model_runs=table('model_runs',fk('model_id','ml_models'),s('status'),Column('metrics',JSON))
predictions=table('predictions',fk('run_id','model_runs'),Column('result',JSON))
customer_metrics_daily=table('customer_metrics_daily',fk('customer_id','customers'),Column('day',DateTime,nullable=False),money('revenue'),UniqueConstraint('customer_id','day'))
sales_summary_monthly=table('sales_summary_monthly',fk('territory_id','territories'),Column('month',DateTime,nullable=False),money('revenue'),UniqueConstraint('territory_id','month'))
reports=table('reports',fk('user_id','users'),s('status'),Column('parameters',JSON),Column('artifact_path',String(255)))
audit_logs=table('audit_logs',Column('user_id',Integer,ForeignKey('users.id')),s('action'),Column('details',JSON))
Index('ix_orders_customer_date',orders.c.customer_id,orders.c.ordered_at)
Index('ix_customers_territory_rep',customers.c.territory_id,customers.c.sales_rep_id)

CORE_TABLES = tuple(metadata.tables.values())

sales_returns = Table(
    'sales_returns',
    metadata,
    Column('id', Integer, primary_key=True),
    Column('external_id', String(255), nullable=False),
    Column('order_id', Integer, ForeignKey('orders.id'), nullable=False, index=True),
    Column('product_id', Integer, ForeignKey('products.id'), nullable=False, index=True),
    Column('returned_at', DateTime, nullable=False, index=True),
    Column('quantity', Integer, nullable=False),
    money('refund_amount'),
    Column('created_at', DateTime, server_default=func.now(), nullable=False),
    UniqueConstraint('external_id', 'product_id'),
    CheckConstraint('quantity > 0', name='ck_sales_returns_positive_quantity'),
    CheckConstraint('refund_amount >= 0', name='ck_sales_returns_nonnegative_amount'),
)
RETURN_TABLES = (sales_returns,)

advanced_models = Table(
    'advanced_models', metadata,
    Column('id', String(36), primary_key=True),
    Column('name', String(255), nullable=False),
    Column('model_type', String(64), nullable=False),
    Column('version', Integer, nullable=False),
    Column('active', Boolean, nullable=False, default=False),
    Column('model_metadata', JSON, nullable=False),
    Column('artifact_path', String(255), nullable=False),
    Column('created_at', DateTime, server_default=func.now(), nullable=False),
    UniqueConstraint('name', 'version'),
)
advanced_training_jobs = Table(
    'advanced_training_jobs', metadata,
    Column('id', String(36), primary_key=True),
    Column('status', String(32), nullable=False),
    Column('result', JSON),
    Column('created_at', DateTime, server_default=func.now(), nullable=False),
    Column('updated_at', DateTime, server_default=func.now(), nullable=False),
)
prediction_history = Table(
    'prediction_history', metadata,
    Column('id', String(36), primary_key=True),
    Column('model_id', String(36), ForeignKey('advanced_models.id'), nullable=False, index=True),
    Column('result', JSON, nullable=False),
    Column('created_at', DateTime, server_default=func.now(), nullable=False),
)
datasets = Table(
    'datasets', metadata,
    Column('id', String(36), primary_key=True),
    Column('owner_id', Integer, ForeignKey('users.id'), nullable=False, index=True),
    Column('filename', String(255), nullable=False),
    Column('row_count', Integer, nullable=False),
    Column('column_count', Integer, nullable=False),
    Column('created_at', DateTime, server_default=func.now(), nullable=False),
)
EXTENSION_TABLES = (advanced_models, advanced_training_jobs, prediction_history, datasets)

revoked_access_tokens = Table(
    'revoked_access_tokens',
    metadata,
    Column('token_hash', String(64), primary_key=True),
    Column('expires_at', DateTime, nullable=False, index=True),
)
TOKEN_REVOCATION_TABLES = (revoked_access_tokens,)

disabled_users = Table(
    'disabled_users',
    metadata,
    Column('user_id', Integer, ForeignKey('users.id'), primary_key=True),
    Column('disabled_at', DateTime, server_default=func.now(), nullable=False),
)
DISABLED_USER_TABLES = (disabled_users,)

sale_lines = customers.join(orders).join(order_items)
sale_amount = order_items.c.quantity * order_items.c.unit_price

priority_entries = table(
    'priority_entries',
    fk('customer_id', 'customers'),
    Column('as_of_date', Date, nullable=False, index=True),
    Column('priority_score', Numeric(28, 4), nullable=False),
    Column('value_at_risk', Numeric(24, 2), nullable=False),
    Column('expansion_value', Numeric(24, 2), nullable=False),
    Column('holdout', Boolean, nullable=False),
    Column('comparison_enabled', Boolean, nullable=False),
    Column('status', String(32), nullable=False),
    Column('snapshot', JSON, nullable=False),
    UniqueConstraint('customer_id', 'as_of_date'),
)
priority_status_history = table(
    'priority_status_history',
    fk('priority_id', 'priority_entries'),
    fk('changed_by', 'users'),
    Column('status', String(32), nullable=False),
    Column('reason', String(255), nullable=False),
    Column('notes', Text),
    Column('snooze_until', Date),
    Column('changed_at', DateTime, nullable=False, index=True),
)
priority_runs = table(
    'priority_runs',
    Column('as_of_date', Date, nullable=False, index=True),
    Column('status', String(32), nullable=False),
    Column('counts', JSON),
    Column('error', Text),
    Column('data_warnings', JSON),
    Column('finished_at', DateTime),
)
priority_lock = Table(
    'priority_lock', metadata,
    Column('id', Integer, primary_key=True),
)
PRIORITY_TABLES = (priority_entries, priority_status_history, priority_runs, priority_lock)


quality_reviews = Table(
    'quality_reviews', metadata,
    Column('id', Integer, primary_key=True, autoincrement=False),
    Column('status', String(24), nullable=False),
    Column('note', Text),
    fk('reviewed_by', 'users'),
    Column('reviewed_at', DateTime, nullable=False),
)
rep_targets = table(
    'rep_targets', fk('rep_id', 'users'), Column('month', Date, nullable=False),
    money('amount'), UniqueConstraint('rep_id', 'month'),
)
territory_targets = table(
    'territory_targets', fk('territory_id', 'territories'), Column('month', Date, nullable=False),
    money('amount'), UniqueConstraint('territory_id', 'month'),
)
customer_visit_locations = Table(
    'customer_visit_locations', metadata,
    Column('customer_id', Integer, ForeignKey('customers.id'), primary_key=True),
    Column('latitude', Numeric(9, 6), nullable=False),
    Column('longitude', Numeric(9, 6), nullable=False),
    Column('duration_minutes', Integer, nullable=False),
)
visit_plans = table(
    'visit_plans', fk('rep_id', 'users'), Column('as_of_date', Date, nullable=False),
    Column('plan', JSON, nullable=False),
)
SALES_TOOLS_TABLES = (
    quality_reviews, rep_targets, territory_targets, customer_visit_locations, visit_plans,
)


def engine(): return create_engine(os.environ['DATABASE_URL'],pool_pre_ping=True)
