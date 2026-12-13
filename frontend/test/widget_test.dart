import 'package:flutter_test/flutter_test.dart';
import 'package:fintrack/main.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

void main() {
  testWidgets('renders FinTrack dashboard shell', (tester) async {
    await tester.pumpWidget(const ProviderScope(child: FinTrackApp()));
    expect(find.text('FinTrack'), findsOneWidget);
    expect(find.text('Iniciar sesión'), findsOneWidget);
  });
}
