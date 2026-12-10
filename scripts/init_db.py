from platform_core.database import metadata, engine
if __name__ == '__main__':
    metadata.create_all(engine())
