package org.sitwell.companion

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Build
import android.os.SystemClock
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel

/**
 * Hosts Flutter and exposes two small platform channels:
 *  - org.sitwell.companion/device: device name, step sensor availability and
 *    SystemClock.elapsedRealtimeNanos() (the clock used by sensor timestamps);
 *  - org.sitwell.companion/steps: raw TYPE_STEP_DETECTOR / TYPE_STEP_COUNTER
 *    samples, ported from the old PhoneSyncService. Step logic lives in Dart
 *    (lib/features/motion/step_activity.dart).
 */
class MainActivity : FlutterActivity() {
    private var stepListener: SensorEventListener? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val messenger = flutterEngine.dartExecutor.binaryMessenger
        val sensors = getSystemService(Context.SENSOR_SERVICE) as SensorManager?

        MethodChannel(messenger, "org.sitwell.companion/device").setMethodCallHandler { call, result ->
            when (call.method) {
                "deviceName" -> {
                    val maker = Build.MANUFACTURER.orEmpty().replaceFirstChar { it.uppercase() }
                    val model = Build.MODEL.orEmpty()
                    val name = if (model.startsWith(maker, ignoreCase = true)) model else "$maker $model"
                    result.success(name.trim().ifEmpty { "Android 手机" }.take(80))
                }
                "elapsedRealtimeNanos" -> result.success(SystemClock.elapsedRealtimeNanos())
                "hasStepSensor" -> result.success(
                    sensors?.getDefaultSensor(Sensor.TYPE_STEP_DETECTOR) != null ||
                        sensors?.getDefaultSensor(Sensor.TYPE_STEP_COUNTER) != null
                )
                else -> result.notImplemented()
            }
        }

        EventChannel(messenger, "org.sitwell.companion/steps").setStreamHandler(object : EventChannel.StreamHandler {
            override fun onListen(arguments: Any?, events: EventChannel.EventSink) {
                if (sensors == null) {
                    events.error("unavailable", "No sensor service", null)
                    return
                }
                val listener = object : SensorEventListener {
                    override fun onSensorChanged(sample: SensorEvent) {
                        if (sample.values.isEmpty() || !sample.values[0].isFinite()) return
                        val counter = sample.sensor.type == Sensor.TYPE_STEP_COUNTER
                        events.success(
                            mapOf(
                                "type" to if (counter) "counter" else "detector",
                                "value" to Math.round(sample.values[0].toDouble()),
                                "timestamp" to sample.timestamp,
                            )
                        )
                    }

                    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
                }
                // Prefer the detector (per-step events), fall back to the counter, like the old app.
                for (type in intArrayOf(Sensor.TYPE_STEP_DETECTOR, Sensor.TYPE_STEP_COUNTER)) {
                    val sensor = sensors.getDefaultSensor(type) ?: continue
                    try {
                        if (sensors.registerListener(listener, sensor, SensorManager.SENSOR_DELAY_NORMAL)) {
                            stepListener = listener
                            return
                        }
                    } catch (denied: SecurityException) {
                        events.error("permission", "ACTIVITY_RECOGNITION not granted", null)
                        return
                    }
                }
                events.error("unavailable", "No step sensor", null)
            }

            override fun onCancel(arguments: Any?) {
                stepListener?.let { sensors?.unregisterListener(it) }
                stepListener = null
            }
        })
    }

    override fun onDestroy() {
        stepListener?.let { (getSystemService(Context.SENSOR_SERVICE) as SensorManager?)?.unregisterListener(it) }
        stepListener = null
        super.onDestroy()
    }
}
