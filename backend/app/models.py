from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


class Base(DeclarativeBase):
    pass
class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )

    name: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    ecosystem: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    repository_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    analyses: Mapped[list["Analysis"]] = relationship(
        back_populates="project"
    )
    manifest_uploads: Mapped[list["ManifestUpload"]] = relationship(
    back_populates="project",
    passive_deletes="all",
)



class Analysis(Base):
    __tablename__ = "analyses"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="analyses_status_check",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )

    dependency_name: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    current_version: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    target_version: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'pending'"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    project: Mapped["Project"] = relationship(
        back_populates="analyses"
    )




class ManifestUpload(Base):
    __tablename__ = "manifest_uploads"

    __table_args__ = (
        CheckConstraint(
            "filename IN ('requirements.txt', "
            "'pyproject.toml', 'package.json')",
            name="manifest_uploads_filename_check",
        ),
        CheckConstraint(
            "ecosystem IN ('python', 'javascript')",
            name="manifest_uploads_ecosystem_check",
        ),
        Index(
            "ix_manifest_uploads_project_id",
            "project_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )

    filename: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    ecosystem: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    project: Mapped["Project"] = relationship(
        back_populates="manifest_uploads"
    )

    dependencies: Mapped[list["ManifestDependency"]] = relationship(
        back_populates="manifest_upload",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ManifestDependency(Base):
    __tablename__ = "manifest_dependencies"

    __table_args__ = (
        Index(
            "ix_manifest_dependencies_upload_id",
            "manifest_upload_id",
        ),
        Index(
            "ix_manifest_dependencies_name",
            "name",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )

    manifest_upload_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "manifest_uploads.id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    requested_specifier: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("''"),
    )

    extras: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        server_default=text("ARRAY[]::TEXT[]"),
    )

    marker: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    direct_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    dependency_group: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    manifest_upload: Mapped["ManifestUpload"] = relationship(
        back_populates="dependencies"
    )




class RAGDocument(Base):
    __tablename__ = "rag_documents"

    __table_args__ = (
        Index(
            "ix_rag_documents_package_version",
            "package_name",
            "version",
        ),
        UniqueConstraint(
            "package_name",
            "version",
            "source_url",
            "chunk_index",
            name="uq_rag_documents_chunk_identity",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        Identity(always=True),
        primary_key=True,
    )

    package_name: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index: Mapped[int] = mapped_column(BigInteger, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )