import os
from sqlalchemy import select, insert
from werkzeug.security import generate_password_hash
from platform_core.database import engine, metadata, roles, users

def main():
    e=engine(); metadata.create_all(e)
    password=os.environ['ADMIN_PASSWORD']
    if len(password)<12: raise ValueError('Minimum 12 characters')
    with e.begin() as c:
        for role in ('admin','analyst','territory_manager','sales_rep'):
            if c.execute(select(roles.c.id).where(roles.c.name==role)).scalar() is None: c.execute(insert(roles).values(name=role))
        email=os.environ['ADMIN_EMAIL']; rid=c.execute(select(roles.c.id).where(roles.c.name=='admin')).scalar_one()
        if c.execute(select(users.c.id).where(users.c.email==email)).scalar() is None: c.execute(insert(users).values(email=email,password_hash=generate_password_hash(password),role_id=rid))
if __name__=='__main__': main()
