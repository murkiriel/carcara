package exemplo.carcara

import android.app.Activity
import android.os.Bundle
import org.maplibre.android.MapLibre
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import java.io.File

/**
 * Um estado do Carcará na tela, sem internet. Dependência: `org.maplibre.gl:android-sdk:13.4.1`.
 *
 * Antes de abrir, ponha em `filesDir/carcara/` o pacote (`carcara-DF.pmtiles`) e, em `filesDir/carcara/recursos/`, o
 * conteúdo do `carcara-recursos.tar.gz` (`fonts/`, `sprites/` e `styles/`). Confira o sha256 dos dois pelo
 * `catalogo.json` antes de usar.
 */
class OfflineMapActivity : Activity() {
    private lateinit var mapView: MapView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        MapLibre.getInstance(this)

        val folder = File(filesDir, "carcara")
        val resources = File(folder, "recursos")
        val pack = File(folder, "carcara-DF.pmtiles")
        // O estilo pronto traz dois marcadores: onde estão os recursos e de onde vêm os tiles. Para dirigir, há
        // dirigir-dia.json e dirigir-noite.json nos recursos das gerações feitas depois de 2027-01-03.
        val style = File(resources, "styles/light.json").readText()
            .replace("{recursos}", "file://${resources.absolutePath}")
            .replace("{tiles}", "pmtiles://file://${pack.absolutePath}")

        mapView = MapView(this)
        setContentView(mapView)
        mapView.onCreate(savedInstanceState)
        mapView.getMapAsync { map ->
            map.setStyle(Style.Builder().fromJson(style))
            map.cameraPosition = CameraPosition.Builder().target(LatLng(-15.7942, -47.8825)).zoom(13.0).build()
        }
    }

    override fun onStart() {
        super.onStart()
        mapView.onStart()
    }

    override fun onResume() {
        super.onResume()
        mapView.onResume()
    }

    override fun onPause() {
        mapView.onPause()
        super.onPause()
    }

    override fun onStop() {
        mapView.onStop()
        super.onStop()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        mapView.onSaveInstanceState(outState)
    }

    override fun onLowMemory() {
        super.onLowMemory()
        mapView.onLowMemory()
    }

    override fun onDestroy() {
        mapView.onDestroy()
        super.onDestroy()
    }
}
