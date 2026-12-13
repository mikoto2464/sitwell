import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../../ui/common.dart';
import 'link_uri.dart';

/// Scans the desktop's `sitwell://link?...` QR code and pops with the raw text.
class ScanPage extends StatefulWidget {
  const ScanPage({super.key});

  @override
  State<ScanPage> createState() => _ScanPageState();
}

class _ScanPageState extends State<ScanPage> {
  final _controller = MobileScannerController(formats: const [BarcodeFormat.qrCode]);
  String _hint = '将电脑上的二维码放入画面。';
  bool _done = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _onDetect(BarcodeCapture capture) {
    if (_done) return;
    for (final barcode in capture.barcodes) {
      final raw = barcode.rawValue;
      if (raw == null) continue;
      try {
        parseLinkUri(raw);
      } on FormatException catch (e) {
        setState(() => _hint = e.message);
        continue;
      }
      _done = true;
      Navigator.of(context).pop(raw);
      return;
    }
  }

  @override
  Widget build(BuildContext context) {
    return PageBody(title: '扫描坐伴二维码', children: [
      Muted(_hint, size: 15),
      const SizedBox(height: 8),
      ClipRRect(
        borderRadius: BorderRadius.circular(17),
        child: SizedBox(
          height: 360,
          child: MobileScanner(
            controller: _controller,
            onDetect: _onDetect,
            errorBuilder: (context, error) => Container(
              color: Palette.ink,
              alignment: Alignment.center,
              padding: const EdgeInsets.all(24),
              child: Text(
                error.errorCode == MobileScannerErrorCode.permissionDenied
                    ? '允许相机权限后才能扫码。'
                    : '无法打开相机，请确认相机权限后重试。',
                style: const TextStyle(color: Colors.white),
                textAlign: TextAlign.center,
              ),
            ),
          ),
        ),
      ),
    ]);
  }
}
