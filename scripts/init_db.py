from platform_core.database import engine, metadata

if __name__ == '__main__':
    metadata.create_all(engine())
