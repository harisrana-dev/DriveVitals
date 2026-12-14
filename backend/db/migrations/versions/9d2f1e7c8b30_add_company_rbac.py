"""Add company-scoped accounts and platform access auditing."""

from alembic import op
import sqlalchemy as sa

revision = "9d2f1e7c8b30"
down_revision = "a4b5c6d7e8f9"
branch_labels = None
depends_on = None

LEGACY_COMPANY_ID = "00000000-0000-0000-0000-000000000001"


def timestamps():
    return [
        sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
        for name in ("created_at", "updated_at")
    ]


def upgrade():
    companies = op.create_table(
        "companies",
        sa.Column("company_id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        *timestamps(),
    )
    op.bulk_insert(companies, [{"company_id": LEGACY_COMPANY_ID, "name": "Legacy Fleet"}])
    op.add_column("users", sa.Column("company_id", sa.String(36)))
    op.add_column("users", sa.Column("vehicle_id", sa.String(36)))
    op.execute(sa.text(f"UPDATE users SET company_id = '{LEGACY_COMPANY_ID}'"))
    op.create_foreign_key("fk_users_company", "users", "companies", ["company_id"], ["company_id"])
    op.create_index("ix_users_company_id", "users", ["company_id"])

    op.alter_column("users", "role", server_default=None)
    op.alter_column("users", "role", type_=sa.String(20), postgresql_using="role::text")
    op.execute("DROP TYPE user_role")
    op.alter_column("users", "role", server_default="operator")
    op.create_check_constraint(
        "ck_users_role", "users",
        "role IN ('super_admin', 'admin', 'sub_admin', 'operator', 'viewer', 'truck')",
    )
    op.create_check_constraint(
        "ck_users_company_scope", "users", "(role = 'super_admin') = (company_id IS NULL)"
    )
    op.create_check_constraint(
        "ck_users_truck_assignment", "users", "(role = 'truck') = (vehicle_id IS NOT NULL)"
    )
    op.create_table(
        "access_events",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("company_id", sa.String(36), sa.ForeignKey("companies.company_id"), nullable=False),
        sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("target_id", sa.String(36), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        *timestamps(),
    )
    op.create_index("ix_access_events_company_id", "access_events", ["company_id"])


def downgrade():
    # Refuse to collapse isolated companies and roles back into the shared fleet.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM companies WHERE company_id <> '00000000-0000-0000-0000-000000000001')
               OR EXISTS (SELECT 1 FROM users WHERE role NOT IN ('admin', 'operator', 'viewer')) THEN
                RAISE EXCEPTION 'Cannot downgrade company RBAC with provisioned companies or new roles';
            END IF;
        END $$;
    """)
    op.drop_table("access_events")
    op.drop_constraint("ck_users_truck_assignment", "users", type_="check")
    op.drop_constraint("ck_users_company_scope", "users", type_="check")
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.execute("CREATE TYPE user_role AS ENUM ('admin', 'operator', 'viewer')")
    op.alter_column("users", "role", server_default=None)
    op.execute("ALTER TABLE users ALTER COLUMN role TYPE user_role USING role::user_role")
    op.alter_column("users", "role", server_default="operator")
    op.drop_index("ix_users_company_id", table_name="users")
    op.drop_constraint("fk_users_company", "users", type_="foreignkey")
    op.drop_column("users", "vehicle_id")
    op.drop_column("users", "company_id")
    op.drop_table("companies")
