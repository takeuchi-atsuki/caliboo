"""CLIによるリビジョン作成と、アプリから渡された接続の両方に対応する。"""

from alembic import context
from sqlalchemy.engine import Connection

from caliboo_api.config import get_settings
from caliboo_api.extension_models import Base
from caliboo_api.migrate import migration_transaction


def run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


existing = context.config.attributes.get("connection")
if existing is None:
    with migration_transaction(get_settings().database_url) as transaction:
        run(transaction)
else:
    run(existing)
