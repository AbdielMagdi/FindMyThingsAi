"""Inventory Object CRUD, image upload, verify, and report-moved REST endpoints."""
import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.exceptions import BadRequestError
from app.database.session import get_db
from app.models.enums import ImageSourceType
from app.models.user import User
from app.schemas.object import (
    BoundingBox,
    InventoryObjectOut,
    ObjectImageOut,
    RegisterObjectRequest,
    ReportObjectMovedRequest,
    UpdateObjectRequest,
    VerifyObjectLocationRequest,
)
from app.services.object_service import ObjectService

router = APIRouter(prefix="/objects", tags=["Inventory Objects"])


@router.get(
    "",
    response_model=list[InventoryObjectOut],
    summary="List household inventory objects with optional filters",
)
def list_objects(
    household_id: str = Query(..., description="Household UUID"),
    location_id: str | None = Query(default=None),
    category: str | None = Query(default=None),
    freshness_status: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    documents_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InventoryObjectOut]:
    return ObjectService(db).list_objects(
        user=current_user,
        household_id=household_id,
        location_id=location_id,
        category=category,
        freshness_status=freshness_status,
        include_archived=include_archived,
        documents_only=documents_only,
        search=search,
    )


@router.post(
    "",
    response_model=InventoryObjectOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register an inventory object (supports JSON body or multipart image + metadata)",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": RegisterObjectRequest.model_json_schema(),
                },
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "image": {"type": "string", "format": "binary"},
                            "metadata": {
                                "type": "string",
                                "description": "JSON-serialized RegisterObjectRequest",
                            },
                        },
                        "required": ["metadata"],
                    }
                },
            },
        }
    },
)
async def register_object(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryObjectOut:
    content_type = (request.headers.get("content-type") or "").lower()
    image_bytes: bytes | None = None
    image_ct: str | None = None
    image_name: str | None = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        raw_meta = form.get("metadata")
        if not raw_meta or not isinstance(raw_meta, str):
            raise BadRequestError("Multipart registration requires a JSON 'metadata' form field.")
        try:
            meta_dict: dict[str, Any] = json.loads(raw_meta)
            payload = RegisterObjectRequest.model_validate(meta_dict)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise BadRequestError(f"Invalid metadata payload: {exc}") from exc

        upload = form.get("image")
        if upload is not None and hasattr(upload, "read"):
            image_bytes = await upload.read()  # type: ignore[union-attr]
            image_ct = getattr(upload, "content_type", None)
            image_name = getattr(upload, "filename", None)
    else:
        try:
            body = await request.json()
            payload = RegisterObjectRequest.model_validate(body)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise BadRequestError(f"Invalid JSON payload: {exc}") from exc

    return ObjectService(db).register_object(
        user=current_user,
        payload=payload,
        image_bytes=image_bytes,
        image_content_type=image_ct,
        image_filename=image_name,
    )


@router.get(
    "/{object_id}",
    response_model=InventoryObjectOut,
    summary="Get full details of an inventory object including images and freshness",
)
def get_object_details(
    object_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryObjectOut:
    return ObjectService(db).get_object(current_user, object_id)


@router.put(
    "/{object_id}",
    response_model=InventoryObjectOut,
    summary="Update object metadata or storage location",
)
def update_object(
    object_id: str,
    payload: UpdateObjectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryObjectOut:
    return ObjectService(db).update_object(current_user, object_id, payload)


@router.delete(
    "/{object_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Permanently delete an inventory object and its stored images (admin/owner)",
)
def delete_object(
    object_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    ObjectService(db).delete_object(current_user, object_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{object_id}/archive",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Soft-archive an inventory object",
)
def archive_object(
    object_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    ObjectService(db).archive_object(current_user, object_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{object_id}/verify",
    response_model=InventoryObjectOut,
    summary="Confirm an object's current location and append a verification observation",
)
def verify_object_location(
    object_id: str,
    payload: VerifyObjectLocationRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryObjectOut:
    return ObjectService(db).verify_location(
        current_user,
        object_id,
        payload or VerifyObjectLocationRequest(),
    )


@router.post(
    "/{object_id}/report-moved",
    response_model=InventoryObjectOut,
    summary="Report that an object was moved (optionally providing the new confirmed location)",
)
def report_object_moved(
    object_id: str,
    payload: ReportObjectMovedRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryObjectOut:
    return ObjectService(db).report_moved(
        current_user,
        object_id,
        payload or ReportObjectMovedRequest(),
    )


@router.post(
    "/{object_id}/images",
    response_model=ObjectImageOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload an additional photograph for an existing inventory object",
)
async def upload_object_image(
    object_id: str,
    file: UploadFile = File(...),
    is_primary: bool = Form(default=False),
    source_type: ImageSourceType = Form(default=ImageSourceType.CAMERA),
    bbox_json: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ObjectImageOut:
    bbox: BoundingBox | None = None
    if bbox_json:
        try:
            bbox = BoundingBox.model_validate(json.loads(bbox_json))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise BadRequestError(f"Invalid bbox_json: {exc}") from exc

    image_bytes = await file.read()
    return ObjectService(db).add_image(
        user=current_user,
        object_id=object_id,
        image_bytes=image_bytes,
        content_type=file.content_type,
        filename=file.filename,
        is_primary=is_primary,
        source_type=source_type,
        bbox=bbox,
    )


@router.delete(
    "/{object_id}/images/{image_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an object image from storage and metadata table",
)
def delete_object_image(
    object_id: str,
    image_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    ObjectService(db).delete_image(current_user, object_id, image_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
