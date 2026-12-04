from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import database

BASE_DIR = Path(__file__).resolve().parent
database.init_db()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="Smart Pharmacy Tracker (Single Store)", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class StockInRequest(BaseModel):
    brand_name: str = Field(..., min_length=1)
    composition: str = ""
    rack_code: str = ""
    batch_no: str = Field(..., min_length=1)
    expiry_date: date
    qty: int = Field(..., gt=0)
    mrp: float = Field(..., ge=0)
    ptr: float = Field(..., ge=0)
    reorder_level: int = Field(20, ge=0)


class ProductUpdateRequest(BaseModel):
    brand_name: str = Field(..., min_length=1)
    composition: str = ""
    rack_code: str = ""
    reorder_level: int = Field(20, ge=0)


class BatchUpdateRequest(BaseModel):
    batch_no: str = Field(..., min_length=1)
    expiry_date: date
    qty_remaining: int = Field(..., ge=0)
    mrp: float = Field(..., ge=0)
    ptr: float = Field(..., ge=0)


class SaleRequest(BaseModel):
    product_id: int
    qty: int = Field(..., gt=0)
    sale_date: date | None = None


@app.get("/")
def serve_dashboard():
    return FileResponse(BASE_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/dashboard")
def get_dashboard(report_date: date | None = None):
    return database.get_dashboard_data(report_date.isoformat() if report_date else None)


@app.post("/api/stock")
def add_stock(payload: StockInRequest):
    try:
        return database.add_stock(
            brand_name=payload.brand_name,
            batch_no=payload.batch_no,
            expiry_date=payload.expiry_date.isoformat(),
            qty=payload.qty,
            mrp=payload.mrp,
            ptr=payload.ptr,
            composition=payload.composition,
            rack_code=payload.rack_code,
            reorder_level=payload.reorder_level,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/products/{product_id}")
def update_product(product_id: int, payload: ProductUpdateRequest):
    try:
        return database.update_product(
            product_id=product_id,
            brand_name=payload.brand_name,
            composition=payload.composition,
            rack_code=payload.rack_code,
            reorder_level=payload.reorder_level,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/products/{product_id}")
def delete_product(product_id: int, force: bool = False):
    try:
        return database.delete_product(product_id, force=force)
    except database.ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.put("/api/batches/{batch_id}")
def update_batch(batch_id: int, payload: BatchUpdateRequest):
    try:
        return database.update_batch(
            batch_id=batch_id,
            batch_no=payload.batch_no,
            expiry_date=payload.expiry_date.isoformat(),
            qty_remaining=payload.qty_remaining,
            mrp=payload.mrp,
            ptr=payload.ptr,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/batches/{batch_id}")
def delete_batch(batch_id: int, force: bool = False):
    try:
        return database.delete_batch(batch_id, force=force)
    except database.ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/sales")
def record_sale(payload: SaleRequest):
    try:
        return database.record_sale_fefo(
            product_id=payload.product_id,
            qty_to_sell=payload.qty,
            sale_date=payload.sale_date.isoformat() if payload.sale_date else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/sales/{sale_id}")
def undo_sale(sale_id: int):
    try:
        return database.undo_sale(sale_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))