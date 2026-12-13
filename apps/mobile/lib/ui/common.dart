import 'dart:async';

import 'package:flutter/material.dart';

/// Palette carried over from the old Java app.
abstract final class Palette {
  static const ink = Color(0xff14283e);
  static const accent = Color(0xff0f7069);
  static const canvas = Color(0xffedf2f5);
  static const muted = Color(0xff4f6678);
  static const line = Color(0xffdae4ec);
  static const water = Color(0xffe9f1fa);
  static const move = Color(0xffe5f4f0);
  static const onInk = Color(0xffd1e8ea);
}

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: Palette.accent,
    primary: Palette.accent,
    surface: Colors.white,
  );
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: Palette.canvas,
    appBarTheme: const AppBarTheme(
      backgroundColor: Palette.canvas,
      foregroundColor: Palette.ink,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      titleTextStyle: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: Palette.ink),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size.fromHeight(46),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(11)),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size.fromHeight(46),
        foregroundColor: Palette.ink,
        backgroundColor: Colors.white,
        side: const BorderSide(color: Palette.line),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(11)),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(11)),
    ),
  );
}

/// Page route with the old app's transition: ~180 ms, 14 dp horizontal slide
/// plus fade from 0.76, decelerating.
class SitWellRoute<T> extends PageRouteBuilder<T> {
  SitWellRoute(WidgetBuilder builder)
      : super(
          transitionDuration: const Duration(milliseconds: 180),
          reverseTransitionDuration: const Duration(milliseconds: 180),
          pageBuilder: (context, _, _) => builder(context),
          transitionsBuilder: (context, animation, secondary, child) {
            final curved = CurvedAnimation(parent: animation, curve: Curves.decelerate);
            return AnimatedBuilder(
              animation: curved,
              child: child,
              builder: (context, child) => Opacity(
                opacity: 0.76 + 0.24 * curved.value,
                child: Transform.translate(offset: Offset(14 * (1 - curved.value), 0), child: child),
              ),
            );
          },
        );
}

Future<T?> go<T>(BuildContext context, WidgetBuilder builder) =>
    Navigator.of(context).push<T>(SitWellRoute<T>(builder));

/// Rounded card like the old `panel()`.
class Panel extends StatelessWidget {
  const Panel({super.key, required this.child, this.color = Colors.white, this.onTap, this.padding});
  final Widget child;
  final Color color;
  final VoidCallback? onTap;
  final EdgeInsetsGeometry? padding;

  @override
  Widget build(BuildContext context) {
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(17),
      side: color == Colors.white ? const BorderSide(color: Palette.line) : BorderSide.none,
    );
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Material(
        color: color,
        shape: shape,
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: padding ?? const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
            child: SizedBox(width: double.infinity, child: child),
          ),
        ),
      ),
    );
  }
}

/// Standard page: title app bar + padded scroll view.
class PageBody extends StatelessWidget {
  const PageBody({super.key, required this.title, required this.children, this.actions});
  final String title;
  final List<Widget> children;
  final List<Widget>? actions;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(title), actions: actions),
      body: SafeArea(
        top: false,
        child: ListView(padding: const EdgeInsets.fromLTRB(20, 8, 20, 24), children: children),
      ),
    );
  }
}

/// Rebuilds every second (countdowns).
class Ticking extends StatefulWidget {
  const Ticking({super.key, required this.builder});
  final WidgetBuilder builder;

  @override
  State<Ticking> createState() => _TickingState();
}

class _TickingState extends State<Ticking> {
  late final Timer _timer;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(milliseconds: 500), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _timer.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => widget.builder(context);
}

class Heading extends StatelessWidget {
  const Heading(this.text, {super.key, this.size = 16, this.color = Palette.ink});
  final String text;
  final double size;
  final Color color;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 3, bottom: 5),
        child: Text(text, style: TextStyle(fontSize: size, fontWeight: FontWeight.bold, color: color)),
      );
}

class Muted extends StatelessWidget {
  const Muted(this.text, {super.key, this.size = 14, this.color = Palette.muted, this.height});
  final String text;
  final double size;
  final Color color;
  final double? height;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 3, bottom: 5),
        child: Text(text, style: TextStyle(fontSize: size, color: color, height: height)),
      );
}

void showMessage(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}

String formatDuration(int seconds) => '${seconds ~/ 60}分${(seconds % 60).toString().padLeft(2, '0')}秒';

String formatLocalTime(DateTime t, {bool withDate = false}) {
  final l = t.toLocal();
  String two(int v) => v.toString().padLeft(2, '0');
  final time = '${two(l.hour)}:${two(l.minute)}';
  return withDate ? '${l.month}月${l.day}日 $time' : time;
}
