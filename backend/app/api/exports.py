from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from app.export.ouvert import collection, document_osm

router = APIRouter(prefix="/api/export")


@router.get("/signalements_verifies.geojson")
def verifies(request: Request):
    return JSONResponse(collection(request.app.state.cx), media_type="application/geo+json")


@router.get("/signalements_synthetiques.geojson")
def synthetiques(request: Request):
    return JSONResponse(collection(request.app.state.cx, synthetique=True), media_type="application/geo+json")


@router.get("/osm_a_examiner.osm")
def osm(request: Request):
    return Response(document_osm(collection(request.app.state.cx)), media_type="application/xml",
                    headers={"Content-Disposition": 'attachment; filename="export_osm_a_examiner.osm"'})
