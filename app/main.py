from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.routers import ai_analysis, health, orders, stats, upload_records, uploads

app = FastAPI(title="订单交期风险预警与分析系统", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(uploads.router, prefix="/api", tags=["uploads"])
app.include_router(upload_records.router, prefix="/api", tags=["upload-records"])
app.include_router(orders.router, prefix="/api", tags=["orders"])
app.include_router(stats.router, prefix="/api", tags=["stats"])
app.include_router(ai_analysis.router, prefix="/api", tags=["ai"])

_ROOT = Path(__file__).resolve().parent.parent
_STATIC_DIR = _ROOT / "static"
_SAMPLE_CSV = _ROOT / "data" / "sample_orders.csv"


@app.get("/")
def index_page():
    return FileResponse(_STATIC_DIR / "index.html")


@app.get("/api/sample-orders.csv")
def download_sample_orders():
    """前端「下载样例」入口，便于联调上传。"""
    return FileResponse(
        _SAMPLE_CSV,
        filename="sample_orders.csv",
        media_type="text/csv; charset=utf-8",
    )


app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


if __name__ == "__main__":
    import uvicorn

    # 请在项目根目录执行：python -m app.main
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=[str(_ROOT)],
    )
