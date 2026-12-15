# 创建 MySQL 连接、 Session 会话、初始化数据库表。
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=20,
    max_overflow=30,
    pool_timeout=30,
    echo=False,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_schema() -> None:
    """轻量幂等迁移：给已存在的 MySQL 老表补新列与多租户索引，解除 llm_prompts 全局单列唯一约束。

    `create_all` 只建缺失的表（如新增的 `users`），不会给老表加列；
    这里在启动时核对 `information_schema`，确保老库平滑升级零宕机。
    只对 MySQL 生效，测试用的 SQLite 由 `create_all` 直接按最新模型建全。
    """
    from sqlalchemy import inspect, text

    if engine.dialect.name != "mysql":
        return
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())

    if "llm_chat_logs" in existing_tables:
        columns = {c["name"] for c in insp.get_columns("llm_chat_logs")}
        if "timings" not in columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE llm_chat_logs ADD COLUMN timings JSON NULL"))

    # 多用户隔离列 user_id（NULL 代表公共基座资源或历史无主数据，非 NULL 代表归属具体注册用户）
    tenant_tables = [
        "conversations",
        "llm_chat_logs",
        "llm_prompts",
        "llm_knowledge_documents",
        "ops_work_orders",
        "agent_checkpoints",
        "agent_traces",
    ]
    for tbl in tenant_tables:
        if tbl not in existing_tables:
            continue
        cols = {c["name"] for c in insp.get_columns(tbl)}
        if "user_id" not in cols:
            idx_name = f"ix_{tbl}_user_id"
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE `{tbl}` ADD COLUMN `user_id` INT NULL"))
                conn.execute(text(f"CREATE INDEX `{idx_name}` ON `{tbl}` (`user_id`)"))

    # 将 llm_prompts 原先全局唯一的 name 索引升级为 (user_id, name) 复合唯一，允许不同用户创建同名 Prompt
    if "llm_prompts" in existing_tables:
        indexes = insp.get_indexes("llm_prompts")
        unique_constrs = insp.get_unique_constraints("llm_prompts")
        single_unique_names: set[str] = set()
        has_composite_uq = False
        has_plain_name_idx = False

        for idx in indexes:
            col_names = idx.get("column_names") or []
            if col_names == ["name"]:
                if idx.get("unique"):
                    single_unique_names.add(idx["name"])
                else:
                    has_plain_name_idx = True
            elif col_names == ["user_id", "name"] and idx.get("unique"):
                has_composite_uq = True

        for uq in unique_constrs:
            col_names = uq.get("column_names") or []
            if col_names == ["name"] and uq.get("name"):
                single_unique_names.add(uq["name"])
            elif col_names == ["user_id", "name"]:
                has_composite_uq = True

        if single_unique_names or not has_composite_uq:
            with engine.begin() as conn:
                for idx_name in single_unique_names:
                    conn.execute(text(f"ALTER TABLE `llm_prompts` DROP INDEX `{idx_name}`"))
                if not has_plain_name_idx:
                    conn.execute(text("CREATE INDEX `ix_llm_prompts_name_lookup` ON `llm_prompts` (`name`)"))
                if not has_composite_uq:
                    conn.execute(
                        text(
                            "ALTER TABLE `llm_prompts` "
                            "ADD CONSTRAINT `uq_prompts_user_name` UNIQUE (`user_id`, `name`)"
                        )
                    )


def init_db():
    import logging
    import app.models.user  # noqa: F401
    import app.models.prompt  # noqa: F401
    import app.models.knowledge  # noqa: F401
    import app.models.chat_log  # noqa: F401
    import app.models.conversation  # noqa: F401
    import app.models.ops  # noqa: F401
    from app.models.ops import seed_default_ops_data

    Base.metadata.create_all(bind=engine)
    _ensure_schema()
    db = SessionLocal()
    try:
        seed_default_ops_data(db)
        from app.services.rag_service import ensure_chroma_owner_metadata
        ensure_chroma_owner_metadata(db)
    except Exception as exc:
        logging.getLogger(__name__).warning("初始化种子数据或向量元数据补齐失败：%s", exc)
    finally:
        db.close()
