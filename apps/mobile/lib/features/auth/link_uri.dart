import '../../api/client.dart';

class LinkTarget {
  const LinkTarget(this.server, this.code);

  /// Normalized server base URL.
  final String server;
  final String code;
}

/// Parses the desktop QR content `sitwell://link?server=<urlencoded>&code=<code>`.
LinkTarget parseLinkUri(String raw) {
  final uri = Uri.tryParse(raw.trim());
  if (uri == null || uri.scheme != 'sitwell' || uri.host != 'link') {
    throw const FormatException('请扫描坐伴电脑端「手机登录」的二维码');
  }
  final server = uri.queryParameters['server'] ?? '';
  final code = uri.queryParameters['code'] ?? '';
  if (code.length < 6 || code.length > 16) throw const FormatException('二维码中的登录码无效');
  return LinkTarget(ApiClient.normalizeServerUrl(server), code);
}
