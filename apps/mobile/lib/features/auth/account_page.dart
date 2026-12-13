import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../api/client.dart';
import '../../ui/common.dart';
import '../home/home_page.dart';
import '../session/app_state.dart';
import 'scan_page.dart';

/// 账号与连接: QR sign-in from the desktop, manual login/register, sign-out.
class AccountPage extends StatefulWidget {
  const AccountPage({super.key});

  @override
  State<AccountPage> createState() => _AccountPageState();
}

class _AccountPageState extends State<AccountPage> {
  final _server = TextEditingController(text: 'http://');
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _name = TextEditingController();
  bool _register = false;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _server.dispose();
    _email.dispose();
    _password.dispose();
    _name.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
      if (mounted) showMessage(context, '已登录');
    } catch (e) {
      _error = describeError(e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _scan(AppState app) async {
    final raw = await go<String>(context, (_) => const ScanPage());
    if (raw == null || !mounted) return;
    await _run(() => app.signInWithLink(raw));
  }

  Future<void> _submit(AppState app) async {
    final email = _email.text.trim();
    final password = _password.text;
    if (email.isEmpty || !email.contains('@')) {
      setState(() => _error = '请输入有效的邮箱。');
      return;
    }
    if (_register && password.length < 8) {
      setState(() => _error = '密码至少 8 位。');
      return;
    }
    await _run(() => _register
        ? app.register(_server.text, email, password, _name.text)
        : app.login(_server.text, email, password));
  }

  @override
  Widget build(BuildContext context) {
    final app = context.watch<AppState>();
    if (app.signedIn) {
      return PageBody(title: '账号与连接', children: [
        Panel(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Heading(app.email),
            Muted('服务器  ${app.serverUrl}'),
            Muted(connectionLabel(app)),
            if (app.problem != null && app.status != SyncStatus.online) Muted(app.problem!, color: Colors.red),
          ]),
        ),
        if (app.serverUrl.startsWith('http://'))
          const Muted('当前使用未加密的 HTTP 连接，仅适用于局域网内测试。', size: 13),
        const SizedBox(height: 8),
        OutlinedButton(
          onPressed: _busy
              ? null
              : () async {
                  final ok = await showDialog<bool>(
                    context: context,
                    builder: (context) => AlertDialog(
                      title: const Text('退出登录？'),
                      content: const Text('未上传的确认记录会被丢弃，已安排的提醒通知会取消。'),
                      actions: [
                        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('取消')),
                        TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('退出')),
                      ],
                    ),
                  );
                  if (ok == true) await app.signOut();
                },
          child: const Text('退出登录'),
        ),
      ]);
    }
    return PageBody(title: '账号与连接', children: [
      if (app.problem != null) Muted(app.problem!, color: Colors.red),
      Panel(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Heading('扫码登录'),
          const Muted('在电脑端坐伴打开「手机登录」，扫描显示的二维码即可登录同一账号。'),
          const SizedBox(height: 8),
          FilledButton(onPressed: _busy ? null : () => _scan(app), child: const Text('扫描电脑二维码')),
        ]),
      ),
      Panel(
        child: AutofillGroup(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Heading(_register ? '注册新账号' : '账号密码登录'),
            const SizedBox(height: 6),
            TextField(
              controller: _server,
              keyboardType: TextInputType.url,
              autocorrect: false,
              decoration: const InputDecoration(labelText: '服务器地址', hintText: 'http://192.168.1.5:8000'),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _email,
              keyboardType: TextInputType.emailAddress,
              autofillHints: const [AutofillHints.email],
              autocorrect: false,
              decoration: const InputDecoration(labelText: '邮箱'),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _password,
              obscureText: true,
              autofillHints: [_register ? AutofillHints.newPassword : AutofillHints.password],
              decoration: InputDecoration(labelText: _register ? '密码（至少 8 位）' : '密码'),
            ),
            if (_register) ...[
              const SizedBox(height: 10),
              TextField(controller: _name, decoration: const InputDecoration(labelText: '昵称（可选）')),
            ],
            const SizedBox(height: 4),
            FilledButton(
              onPressed: _busy ? null : () => _submit(app),
              child: Text(_busy ? '请稍候…' : _register ? '注册并登录' : '登录'),
            ),
            TextButton(
              onPressed: _busy ? null : () => setState(() => _register = !_register),
              child: Text(_register ? '已有账号？去登录' : '没有账号？注册一个'),
            ),
          ]),
        ),
      ),
      if (_error != null) Muted(_error!, color: Colors.red),
    ]);
  }
}
