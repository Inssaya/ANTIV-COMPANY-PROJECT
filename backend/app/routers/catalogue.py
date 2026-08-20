# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Catalogue: projects, lines, equipment.

Reads are available to every authenticated user (technicians need lines and
equipment to log an intervention). Writes are admin-only. Equipment is
soft-deleted (is_active=False) — never hard-deleted once interventions exist.
"""
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from ..deps import AdminUser, CurrentUser, DbSession
from ..models import Equipment, Intervention, Line, Project
from ..schemas import (
    EquipmentCreate,
    EquipmentOut,
    EquipmentUpdate,
    LineCreate,
    LineOut,
    LineUpdate,
    ProjectCreate,
    ProjectOut,
)

router = APIRouter(prefix="/api/catalogue", tags=["catalogue"])


# ---------- Projects ----------
@router.get("/projects", response_model=list[ProjectOut])
def list_projects(_: CurrentUser, db: DbSession) -> list[Project]:
    return list(db.scalars(select(Project).order_by(Project.name)))


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, _: AdminUser, db: DbSession) -> Project:
    if db.scalar(select(Project).where(Project.name == payload.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Project name already exists")
    project = Project(name=payload.name)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def rename_project(project_id: int, payload: ProjectCreate, _: AdminUser, db: DbSession) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if db.scalar(select(Project).where(Project.name == payload.name, Project.id != project_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Project name already exists")
    project.name = payload.name
    db.commit()
    db.refresh(project)
    return project


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, _: AdminUser, db: DbSession) -> None:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if db.scalar(select(func.count()).select_from(Line).where(Line.project_id == project_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Project still has lines; move or delete them first")
    db.delete(project)
    db.commit()


# ---------- Lines ----------
@router.get("/lines", response_model=list[LineOut])
def list_lines(_: CurrentUser, db: DbSession, project_id: int | None = None) -> list[Line]:
    query = select(Line).order_by(Line.name)
    if project_id is not None:
        query = query.where(Line.project_id == project_id)
    return list(db.scalars(query))


@router.post("/lines", response_model=LineOut, status_code=status.HTTP_201_CREATED)
def create_line(payload: LineCreate, _: AdminUser, db: DbSession) -> Line:
    if db.get(Project, payload.project_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if db.scalar(select(Line).where(Line.project_id == payload.project_id, Line.name == payload.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This project already has a line with that name")
    line = Line(name=payload.name, project_id=payload.project_id)
    db.add(line)
    db.commit()
    db.refresh(line)
    return line


@router.patch("/lines/{line_id}", response_model=LineOut)
def update_line(line_id: int, payload: LineUpdate, _: AdminUser, db: DbSession) -> Line:
    line = db.get(Line, line_id)
    if line is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Line not found")
    new_project_id = payload.project_id if payload.project_id is not None else line.project_id
    new_name = payload.name if payload.name is not None else line.name
    if payload.project_id is not None and db.get(Project, payload.project_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    duplicate = db.scalar(
        select(Line).where(Line.project_id == new_project_id, Line.name == new_name, Line.id != line_id)
    )
    if duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, "This project already has a line with that name")
    line.name = new_name
    line.project_id = new_project_id
    db.commit()
    db.refresh(line)
    return line


@router.delete("/lines/{line_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_line(line_id: int, _: AdminUser, db: DbSession) -> None:
    line = db.get(Line, line_id)
    if line is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Line not found")
    if db.scalar(select(func.count()).select_from(Equipment).where(Equipment.line_id == line_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Line still has equipment; move or delete it first")
    db.delete(line)
    db.commit()


# ---------- Equipment ----------
@router.get("/equipment", response_model=list[EquipmentOut])
def list_equipment(
    _: CurrentUser,
    db: DbSession,
    line_id: int | None = None,
    include_inactive: bool = False,
) -> list[Equipment]:
    query = select(Equipment).order_by(Equipment.name)
    if line_id is not None:
        query = query.where(Equipment.line_id == line_id)
    if not include_inactive:
        query = query.where(Equipment.is_active.is_(True))
    return list(db.scalars(query))


def _norm(value: str | None) -> str | None:
    """Trim; treat empty string as NULL (so a blank serial doesn't collide)."""
    if value is None:
        return None
    v = value.strip()
    return v or None


def _guard_serial_unique(db: DbSession, serial_no: str | None, exclude_id: int | None = None) -> None:
    if not serial_no:
        return
    query = select(Equipment).where(Equipment.serial_no == serial_no)
    if exclude_id is not None:
        query = query.where(Equipment.id != exclude_id)
    if db.scalar(query):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Serial number '{serial_no}' is already used by another machine")


@router.post("/equipment", response_model=EquipmentOut, status_code=status.HTTP_201_CREATED)
def create_equipment(payload: EquipmentCreate, _: AdminUser, db: DbSession) -> Equipment:
    if db.get(Line, payload.line_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Line not found")
    if db.scalar(select(Equipment).where(Equipment.line_id == payload.line_id, Equipment.name == payload.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This line already has equipment with that name")
    serial_no = _norm(payload.serial_no)
    _guard_serial_unique(db, serial_no)
    equipment = Equipment(
        name=payload.name,
        line_id=payload.line_id,
        n_shift=payload.n_shift,
        h_shift=payload.h_shift,
        serial_no=serial_no,
        manufacturer=_norm(payload.manufacturer),
        model=_norm(payload.model),
        notes=_norm(payload.notes),
    )
    db.add(equipment)
    db.commit()
    db.refresh(equipment)
    return equipment


@router.patch("/equipment/{equipment_id}", response_model=EquipmentOut)
def update_equipment(equipment_id: int, payload: EquipmentUpdate, _: AdminUser, db: DbSession) -> Equipment:
    equipment = db.get(Equipment, equipment_id)
    if equipment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipment not found")
    new_line_id = payload.line_id if payload.line_id is not None else equipment.line_id
    new_name = payload.name if payload.name is not None else equipment.name
    if payload.line_id is not None and db.get(Line, payload.line_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Line not found")
    duplicate = db.scalar(
        select(Equipment).where(
            Equipment.line_id == new_line_id, Equipment.name == new_name, Equipment.id != equipment_id
        )
    )
    if duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, "This line already has equipment with that name")
    equipment.name = new_name
    equipment.line_id = new_line_id
    if payload.n_shift is not None:
        equipment.n_shift = payload.n_shift
    if payload.h_shift is not None:
        equipment.h_shift = payload.h_shift
    if payload.is_active is not None:
        equipment.is_active = payload.is_active
    if payload.serial_no is not None:
        serial_no = _norm(payload.serial_no)
        _guard_serial_unique(db, serial_no, exclude_id=equipment.id)
        equipment.serial_no = serial_no
    if payload.manufacturer is not None:
        equipment.manufacturer = _norm(payload.manufacturer)
    if payload.model is not None:
        equipment.model = _norm(payload.model)
    if payload.notes is not None:
        equipment.notes = _norm(payload.notes)
    db.commit()
    db.refresh(equipment)
    return equipment


@router.delete("/equipment/{equipment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_equipment(equipment_id: int, _: AdminUser, db: DbSession) -> None:
    """Hard-delete only if the equipment has no interventions; otherwise soft-delete."""
    equipment = db.get(Equipment, equipment_id)
    if equipment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipment not found")
    has_interventions = db.scalar(
        select(func.count()).select_from(Intervention).where(Intervention.equipment_id == equipment_id)
    )
    if has_interventions:
        equipment.is_active = False  # soft-delete: keep history intact
    else:
        db.delete(equipment)
    db.commit()
