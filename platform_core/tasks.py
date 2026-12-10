import os

from celery import Celery

from platform_core.database import engine
from platform_core.repository import procedure

celery=Celery('sales',broker=os.environ.get('REDIS_URL','redis://redis:6379/0'),backend=os.environ.get('REDIS_URL','redis://redis:6379/0'))
celery.conf.update(task_serializer='json',accept_content=['json'],result_serializer='json',beat_schedule={'refresh-sales':{'task':'sales.refresh','schedule':3600}})
@celery.task(name='sales.refresh')
def refresh():
    with engine().begin() as c:
        for name in ('sp_refresh_customer_metrics','sp_refresh_monthly_sales_summary'): procedure(c,name)
@celery.task(bind=True, name='sales.train')
def train(self, payload):
    from services.advanced_service import AdvancedService

    service = AdvancedService(database=engine())
    job_id = self.request.id
    service.update_job(job_id, 'running')
    try:
        result = service.train(**payload)
    except Exception as error:
        service.update_job(job_id, 'failed', {'error': str(error)})
        raise
    service.update_job(job_id, 'completed', result)
    return result
