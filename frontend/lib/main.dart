import 'dart:convert';
// Flutter 3.47+ may report this SDK import as deprecated while material_ui
// is not available in the stable SDK used by this project.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:fl_chart/fl_chart.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:local_auth/local_auth.dart';
import 'package:file_picker/file_picker.dart';

const apiBase = 'http://127.0.0.1:8000/api/v1';
const secureStorage = FlutterSecureStorage();
final appNameProvider = Provider<String>((ref) => 'FinTrack');
final dioClient = Dio(
  BaseOptions(
    baseUrl: apiBase,
    connectTimeout: const Duration(seconds: 10),
    receiveTimeout: const Duration(seconds: 10),
  ),
);
const pendingSyncKey = 'pending_sync_operations';

Future<void> queueSyncOperation(Map<String, dynamic> operation) async {
  final prefs = await SharedPreferences.getInstance();
  final pending = prefs.getStringList(pendingSyncKey) ?? <String>[];
  pending.add(jsonEncode(operation));
  await prefs.setStringList(pendingSyncKey, pending);
}

Future<void> flushPendingOperations(String token) async {
  final prefs = await SharedPreferences.getInstance();
  final pending = prefs.getStringList(pendingSyncKey) ?? <String>[];
  if (pending.isEmpty) return;
  final remaining = <String>[];
  for (final encoded in pending) {
    try {
      final response = await http.post(
        Uri.parse('$apiBase/sync'),
        headers: {
          'Authorization': 'Bearer $token',
          'Content-Type': 'application/json',
        },
        body: jsonEncode({
          'operations': [jsonDecode(encoded)],
        }),
      );
      if (response.statusCode != 200) remaining.add(encoded);
    } catch (_) {
      remaining.add(encoded);
    }
  }
  await prefs.setStringList(pendingSyncKey, remaining);
}

class DashboardArgs {
  final String token;
  final String name;
  const DashboardArgs(this.token, this.name);
}

final appRouter = GoRouter(
  routes: [
    GoRoute(path: '/', builder: (context, state) => const LoginPage()),
    GoRoute(
      path: '/dashboard',
      builder: (context, state) {
        final args = state.extra;
        return args is DashboardArgs
            ? DashboardPage(token: args.token, name: args.name)
            : const LoginPage();
      },
    ),
  ],
);

void main() => runApp(const ProviderScope(child: FinTrackApp()));

class FinTrackApp extends ConsumerWidget {
  const FinTrackApp({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) => MaterialApp.router(
    title: ref.watch(appNameProvider),
    debugShowCheckedModeBanner: false,
    theme: ThemeData(
      useMaterial3: true,
      colorSchemeSeed: const Color(0xFF10B981),
    ),
    darkTheme: ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      colorSchemeSeed: const Color(0xFF10B981),
    ),
    routerConfig: appRouter,
  );
}

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});
  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final email = TextEditingController(text: 'demo@fintrack.app');
  final password = TextEditingController(text: 'Demo1234!');
  bool loading = false;
  bool biometricAvailable = false;
  bool useBiometrics = true;
  final localAuth = LocalAuthentication();
  String? error;

  @override
  void initState() {
    super.initState();
    _prepareBiometrics();
    _restoreSession();
  }

  Future<void> _prepareBiometrics() async {
    try {
      final available =
          await localAuth.canCheckBiometrics ||
          await localAuth.isDeviceSupported();
      if (mounted) setState(() => biometricAvailable = available);
    } catch (_) {
      if (mounted) setState(() => biometricAvailable = false);
    }
  }

  Future<void> _restoreSession() async {
    final token = await secureStorage.read(key: 'access_token');
    final name = await secureStorage.read(key: 'user_name');
    final biometricEnabled =
        await secureStorage.read(key: 'biometric_enabled') == 'true';
    if (token != null && name != null && biometricEnabled) {
      try {
        final authenticated = await localAuth.authenticate(
          localizedReason: 'Confirma tu identidad para abrir FinTrack',
          biometricOnly: false,
          persistAcrossBackgrounding: true,
        );
        if (!authenticated) return;
      } catch (_) {
        return;
      }
    }
    if (mounted && token != null && name != null) {
      context.go('/dashboard', extra: DashboardArgs(token, name));
    }
  }

  Future<void> _login() async {
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final response = await dioClient.post(
        '/auth/login',
        data: {'email': email.text.trim(), 'password': password.text},
      );
      if (response.statusCode != 200) throw Exception('invalid credentials');
      final data = response.data as Map<String, dynamic>;
      await secureStorage.write(
        key: 'access_token',
        value: data['access_token'] as String,
      );
      await secureStorage.write(
        key: 'refresh_token',
        value: data['refresh_token'] as String,
      );
      await secureStorage.write(
        key: 'user_name',
        value: data['user']['full_name'] as String,
      );
      await secureStorage.write(
        key: 'biometric_enabled',
        value: (biometricAvailable && useBiometrics).toString(),
      );
      if (mounted) {
        context.go(
          '/dashboard',
          extra: DashboardArgs(
            data['access_token'] as String,
            data['user']['full_name'] as String,
          ),
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => error =
              'No se pudo iniciar sesión. Verifica la API y el usuario demo.',
        );
      }
    }
    if (mounted) setState(() => loading = false);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 440),
        child: Card(
          margin: const EdgeInsets.all(24),
          child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  'FinTrack',
                  style: Theme.of(context).textTheme.displaySmall?.copyWith(
                    fontWeight: FontWeight.bold,
                    color: Theme.of(context).colorScheme.primary,
                  ),
                ),
                const SizedBox(height: 8),
                const Text('Controla tu dinero, construye tu futuro.'),
                const SizedBox(height: 24),
                TextField(
                  controller: email,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(
                    labelText: 'Correo',
                    prefixIcon: Icon(Icons.email_outlined),
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: password,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Contraseña',
                    prefixIcon: Icon(Icons.lock_outline),
                  ),
                ),
                if (biometricAvailable)
                  SwitchListTile.adaptive(
                    contentPadding: EdgeInsets.zero,
                    value: useBiometrics,
                    onChanged: (value) => setState(() => useBiometrics = value),
                    title: const Text('Usar biometría al abrir'),
                    subtitle: const Text(
                      'La sesión seguirá protegida en este dispositivo',
                    ),
                  ),
                if (error != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 12),
                    child: Text(
                      error!,
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.error,
                      ),
                    ),
                  ),
                const SizedBox(height: 20),
                FilledButton(
                  onPressed: loading ? null : _login,
                  child: Text(loading ? 'Ingresando…' : 'Iniciar sesión'),
                ),
                const SizedBox(height: 12),
                const Text(
                  'Demo de desarrollo: ejecuta scripts/seed_demo.py',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 12),
                ),
              ],
            ),
          ),
        ),
      ),
    ),
  );
}

class DashboardPage extends StatefulWidget {
  final String token;
  final String name;
  const DashboardPage({super.key, required this.token, required this.name});
  @override
  State<DashboardPage> createState() => _DashboardPageState();
}

class _DashboardPageState extends State<DashboardPage> {
  int index = 0;
  Map<String, dynamic>? summary;
  List<dynamic> history = [];
  String status = 'Cargando datos reales…';
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    await flushPendingOperations(widget.token);
    try {
      final response = await http.get(
        Uri.parse('$apiBase/dashboard/summary'),
        headers: {'Authorization': 'Bearer ${widget.token}'},
      );
      final historyResponse = await http.get(
        Uri.parse('$apiBase/dashboard/history'),
        headers: {'Authorization': 'Bearer ${widget.token}'},
      );
      if (response.statusCode != 200) throw Exception();
      final summaryData = jsonDecode(response.body) as Map<String, dynamic>;
      List<dynamic> historyData = history;
      if (historyResponse.statusCode == 200) {
        historyData = jsonDecode(historyResponse.body) as List<dynamic>;
      }
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('dashboard_summary', response.body);
      if (historyResponse.statusCode == 200) {
        await prefs.setString('dashboard_history', historyResponse.body);
      }
      if (mounted) {
        setState(() {
          summary = summaryData;
          history = historyData;
          status = 'Datos sincronizados';
        });
      }
    } catch (_) {
      final prefs = await SharedPreferences.getInstance();
      final cachedSummary = prefs.getString('dashboard_summary');
      final cachedHistory = prefs.getString('dashboard_history');
      if (mounted && cachedSummary != null) {
        setState(() {
          summary = jsonDecode(cachedSummary) as Map<String, dynamic>;
          if (cachedHistory != null) {
            history = jsonDecode(cachedHistory) as List<dynamic>;
          }
          status = 'Mostrando último estado guardado';
        });
      } else if (mounted) {
        setState(() => status = 'No se pudieron cargar tus datos');
      }
    }
  }

  Future<void> _showNotifications() async {
    final response = await http.get(
      Uri.parse('$apiBase/notifications'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (!mounted || response.statusCode != 200) return;
    final notifications = jsonDecode(response.body) as List<dynamic>;
    showModalBottomSheet<void>(
      context: context,
      builder: (sheetContext) => SafeArea(
        child: SizedBox(
          height: 420,
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Text(
                'Notificaciones',
                style: Theme.of(sheetContext).textTheme.titleLarge,
              ),
              const SizedBox(height: 12),
              if (notifications.isEmpty)
                const Text('No tienes notificaciones pendientes.')
              else
                ...notifications.map(
                  (item) => ListTile(
                    leading: Icon(
                      item['read_at'] == null
                          ? Icons.notifications_active_outlined
                          : Icons.notifications_none,
                    ),
                    title: Text(item['title'] as String),
                    subtitle: Text(item['body'] as String),
                    onTap: () async {
                      await http.post(
                        Uri.parse('$apiBase/notifications/${item['id']}/read'),
                        headers: {'Authorization': 'Bearer ${widget.token}'},
                      );
                      if (sheetContext.mounted) Navigator.pop(sheetContext);
                    },
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  String _money(dynamic value) => '\$ ${value ?? '0'} COP';

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, constraints) {
      final wide = constraints.maxWidth >= 900;
      final pages = [
        _home(),
        TransactionsPage(token: widget.token),
        TransactionFormPage(token: widget.token, onSaved: _load),
        BudgetsPage(token: widget.token),
        ProfilePage(token: widget.token, name: widget.name),
      ];
      return Scaffold(
        appBar: AppBar(
          title: const Text('FinTrack'),
          actions: [
            PopupMenuButton<String>(
              tooltip: 'Más módulos',
              onSelected: _openModule,
              itemBuilder: (context) => const [
                PopupMenuItem(value: 'accounts', child: Text('Cuentas')),
                PopupMenuItem(
                  value: 'transfer',
                  child: Text('Transferir entre cuentas'),
                ),
                PopupMenuItem(value: 'goals', child: Text('Metas de ahorro')),
                PopupMenuItem(value: 'debts', child: Text('Deudas')),
                PopupMenuItem(value: 'calendar', child: Text('Calendario')),
                PopupMenuItem(
                  value: 'subscriptions',
                  child: Text('Suscripciones'),
                ),
                PopupMenuItem(value: 'reports', child: Text('Reportes')),
                PopupMenuItem(
                  value: 'data',
                  child: Text('Recibos e importación'),
                ),
                PopupMenuItem(value: 'ai', child: Text('FinTrack AI')),
              ],
            ),
            IconButton(
              onPressed: _showNotifications,
              icon: const Icon(Icons.notifications_none),
            ),
            IconButton(onPressed: _load, icon: const Icon(Icons.refresh)),
          ],
        ),
        body: Row(
          children: [
            if (wide)
              NavigationRail(
                selectedIndex: index,
                onDestinationSelected: (v) => setState(() => index = v),
                labelType: NavigationRailLabelType.all,
                destinations: const [
                  NavigationRailDestination(
                    icon: Icon(Icons.home_outlined),
                    label: Text('Inicio'),
                  ),
                  NavigationRailDestination(
                    icon: Icon(Icons.receipt_long_outlined),
                    label: Text('Movimientos'),
                  ),
                  NavigationRailDestination(
                    icon: Icon(Icons.add_circle_outline),
                    label: Text('Agregar'),
                  ),
                  NavigationRailDestination(
                    icon: Icon(Icons.pie_chart_outline),
                    label: Text('Presupuestos'),
                  ),
                  NavigationRailDestination(
                    icon: Icon(Icons.person_outline),
                    label: Text('Perfil'),
                  ),
                ],
              ),
            Expanded(
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 1200),
                  child: pages[index],
                ),
              ),
            ),
          ],
        ),
        bottomNavigationBar: wide
            ? null
            : NavigationBar(
                selectedIndex: index,
                onDestinationSelected: (v) => setState(() => index = v),
                destinations: const [
                  NavigationDestination(
                    icon: Icon(Icons.home_outlined),
                    label: 'Inicio',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.receipt_long_outlined),
                    label: 'Movimientos',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.add_circle_outline),
                    label: 'Agregar',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.pie_chart_outline),
                    label: 'Presupuestos',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.person_outline),
                    label: 'Perfil',
                  ),
                ],
              ),
      );
    },
  );

  void _openModule(String module) {
    final page = switch (module) {
      'accounts' => AccountsPage(token: widget.token),
      'transfer' => TransferPage(token: widget.token),
      'goals' => GoalsPage(token: widget.token),
      'debts' => DebtsPage(token: widget.token),
      'calendar' => CalendarPage(token: widget.token),
      'subscriptions' => SubscriptionsPage(token: widget.token),
      'reports' => ReportsPage(token: widget.token),
      'data' => DataToolsPage(token: widget.token),
      'ai' => AiPage(token: widget.token),
      _ => null,
    };
    if (page != null) {
      Navigator.of(context).push(MaterialPageRoute(builder: (_) => page));
    }
  }

  Widget _home() => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      Text(
        'Buenos días, ${widget.name} 👋',
        style: Theme.of(
          context,
        ).textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.bold),
      ),
      const SizedBox(height: 6),
      const Text('Tu dinero, más claro. Más cerca de tus metas.'),
      const SizedBox(height: 24),
      Card(
        color: Theme.of(context).colorScheme.primaryContainer,
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Patrimonio neto'),
              const SizedBox(height: 12),
              Text(
                _money(summary?['net_worth']),
                style: Theme.of(context).textTheme.headlineLarge?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  const Icon(Icons.sync),
                  const SizedBox(width: 8),
                  Text(status),
                ],
              ),
            ],
          ),
        ),
      ),
      const SizedBox(height: 20),
      GridView.count(
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        crossAxisCount: MediaQuery.of(context).size.width > 650 ? 3 : 1,
        childAspectRatio: 1.6,
        crossAxisSpacing: 16,
        mainAxisSpacing: 16,
        children: [
          _MetricCard(
            label: 'Disponible',
            value: _money(summary?['available_balance']),
          ),
          _MetricCard(
            label: 'Ingresos del mes',
            value: _money(summary?['monthly_income']),
          ),
          _MetricCard(
            label: 'Gastos del mes',
            value: _money(summary?['monthly_expenses']),
          ),
          _MetricCard(
            label: 'Deuda total',
            value: _money(summary?['total_debt']),
          ),
          _MetricCard(
            label: 'Ahorro acumulado',
            value: _money(summary?['accumulated_savings']),
          ),
          _MetricCard(
            label: 'Capacidad de ahorro',
            value: _money(summary?['savings_capacity']),
          ),
        ],
      ),
      const SizedBox(height: 24),
      _historyChart(),
      const SizedBox(height: 24),
      _expenseChart(),
      const SizedBox(height: 24),
      _dashboardLists(),
      const SizedBox(height: 24),
      Card(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Cuentas conectadas',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 8),
              Text('${summary?['account_count'] ?? 0} cuentas activas'),
            ],
          ),
        ),
      ),
    ],
  );

  Widget _historyChart() {
    if (history.isEmpty) {
      return const Card(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Text('Aún no hay historial suficiente para graficar.'),
        ),
      );
    }
    final spots = history
        .asMap()
        .entries
        .map(
          (entry) => FlSpot(
            entry.key.toDouble(),
            double.tryParse('${entry.value['cumulative_flow']}') ?? 0,
          ),
        )
        .toList();
    final values = spots.map((spot) => spot.y).toList();
    final min = values.reduce((a, b) => a < b ? a : b);
    final max = values.reduce((a, b) => a > b ? a : b);
    final padding = (max - min).abs() * 0.15 + 1;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Evolución del flujo acumulado',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 20),
            SizedBox(
              height: 190,
              child: LineChart(
                LineChartData(
                  minY: min - padding,
                  maxY: max + padding,
                  gridData: const FlGridData(show: true),
                  borderData: FlBorderData(show: false),
                  lineBarsData: [
                    LineChartBarData(
                      spots: spots,
                      isCurved: true,
                      color: Theme.of(context).colorScheme.primary,
                      barWidth: 3,
                      dotData: const FlDotData(show: false),
                      belowBarData: BarAreaData(
                        show: true,
                        color: Theme.of(
                          context,
                        ).colorScheme.primary.withValues(alpha: 0.12),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _expenseChart() {
    final values = (summary?['expense_by_category'] as Map?)?.map(
      (key, value) => MapEntry('$key', double.tryParse('$value') ?? 0),
    );
    if (values == null || values.isEmpty) return const SizedBox.shrink();
    final sections = values.entries.toList().asMap().entries.map((entry) {
      final total = values.values.fold<double>(0, (sum, item) => sum + item);
      final percent = total == 0 ? 0 : entry.value.value / total * 100;
      return PieChartSectionData(
        value: entry.value.value,
        title: '${entry.value.key}\n${percent.toStringAsFixed(0)}%',
        radius: 72,
        titleStyle: const TextStyle(fontSize: 10, fontWeight: FontWeight.bold),
      );
    }).toList();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Gastos por categoría',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 12),
            SizedBox(
              height: 230,
              child: PieChart(
                PieChartData(sections: sections, centerSpaceRadius: 28),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _dashboardLists() {
    final latest = (summary?['latest_transactions'] as List?) ?? const [];
    final upcoming = (summary?['upcoming_payments'] as List?) ?? const [];
    final latestCard = Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Últimos movimientos',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 8),
            if (latest.isEmpty)
              const Text('Sin movimientos recientes.')
            else
              ...latest
                  .take(4)
                  .map(
                    (item) => ListTile(
                      contentPadding: EdgeInsets.zero,
                      dense: true,
                      title: Text('${item['description']}'),
                      trailing: Text(
                        '${item['kind'] == 'income' ? '+' : '-'}\$ ${item['amount']}',
                      ),
                    ),
                  ),
          ],
        ),
      ),
    );
    final upcomingCard = Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Próximos pagos',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 8),
            if (upcoming.isEmpty)
              const Text('Sin pagos próximos.')
            else
              ...upcoming
                  .take(4)
                  .map(
                    (item) => ListTile(
                      contentPadding: EdgeInsets.zero,
                      dense: true,
                      title: Text('${item['title']}'),
                      subtitle: Text('${item['due_at']}'),
                      trailing: item['amount'] == null
                          ? null
                          : Text('\$ ${item['amount']}'),
                    ),
                  ),
          ],
        ),
      ),
    );
    return LayoutBuilder(
      builder: (context, constraints) => constraints.maxWidth < 700
          ? Column(
              children: [latestCard, const SizedBox(height: 16), upcomingCard],
            )
          : Row(
              children: [
                Expanded(child: latestCard),
                const SizedBox(width: 16),
                Expanded(child: upcomingCard),
              ],
            ),
    );
  }
}

class _MetricCard extends StatelessWidget {
  final String label, value;
  const _MetricCard({required this.label, required this.value});
  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label),
          const SizedBox(height: 4),
          Text(
            value,
            style: Theme.of(
              context,
            ).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.bold),
          ),
        ],
      ),
    ),
  );
}

class TransactionsPage extends StatefulWidget {
  final String token;
  const TransactionsPage({super.key, required this.token});
  @override
  State<TransactionsPage> createState() => _TransactionsPageState();
}

class _TransactionsPageState extends State<TransactionsPage> {
  List<dynamic> transactions = [];
  String filter = 'all';
  bool loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final response = await http.get(
        Uri.parse('$apiBase/transactions'),
        headers: {'Authorization': 'Bearer ${widget.token}'},
      );
      if (response.statusCode == 200 && mounted) {
        setState(() {
          transactions = jsonDecode(response.body) as List<dynamic>;
          loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final visible = transactions
        .where((item) => filter == 'all' || item['kind'] == filter)
        .toList();
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              'Movimientos',
              style: Theme.of(context).textTheme.headlineMedium,
            ),
            DropdownButton<String>(
              value: filter,
              items: const [
                DropdownMenuItem(value: 'all', child: Text('Todos')),
                DropdownMenuItem(value: 'income', child: Text('Ingresos')),
                DropdownMenuItem(value: 'expense', child: Text('Gastos')),
              ],
              onChanged: (value) => setState(() => filter = value ?? 'all'),
            ),
          ],
        ),
        const SizedBox(height: 16),
        if (loading)
          const Center(child: CircularProgressIndicator())
        else if (visible.isEmpty)
          const Card(
            child: Padding(
              padding: EdgeInsets.all(24),
              child: Text('Aún no hay movimientos para mostrar.'),
            ),
          )
        else
          ...visible.map(
            (item) => Card(
              child: ListTile(
                leading: CircleAvatar(
                  child: Icon(
                    item['kind'] == 'income'
                        ? Icons.arrow_downward
                        : Icons.arrow_upward,
                  ),
                ),
                title: Text(item['description'] as String),
                subtitle: Text(item['occurred_at']?.toString() ?? ''),
                trailing: Text(
                  '${item['kind'] == 'income' ? '+' : '-'}\$ ${item['amount']}',
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class TransactionFormPage extends StatefulWidget {
  final String token;
  final VoidCallback onSaved;
  const TransactionFormPage({
    super.key,
    required this.token,
    required this.onSaved,
  });
  @override
  State<TransactionFormPage> createState() => _TransactionFormPageState();
}

class _TransactionFormPageState extends State<TransactionFormPage> {
  List<dynamic> accounts = [], categories = [];
  String kind = 'expense';
  String? accountId, categoryId;
  bool loading = true, saving = false;
  final amount = TextEditingController();
  final description = TextEditingController();
  @override
  void initState() {
    super.initState();
    _loadOptions();
  }

  Future<void> _loadOptions() async {
    final headers = {'Authorization': 'Bearer ${widget.token}'};
    try {
      final results = await Future.wait([
        http.get(Uri.parse('$apiBase/accounts'), headers: headers),
        http.get(Uri.parse('$apiBase/categories'), headers: headers),
      ]);
      if (mounted) {
        setState(() {
          accounts = jsonDecode(results[0].body) as List<dynamic>;
          categories = jsonDecode(results[1].body) as List<dynamic>;
          loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> _save() async {
    if (accountId == null ||
        amount.text.isEmpty ||
        description.text.trim().isEmpty) {
      return;
    }
    setState(() => saving = true);
    final payload = {
      'account_id': accountId,
      'category_id': categoryId,
      'kind': kind,
      'amount': amount.text.trim(),
      'description': description.text.trim(),
      'occurred_at': DateTime.now().toUtc().toIso8601String(),
    };
    http.Response? response;
    try {
      response = await http.post(
        Uri.parse('$apiBase/transactions'),
        headers: {
          'Authorization': 'Bearer ${widget.token}',
          'Content-Type': 'application/json',
        },
        body: jsonEncode(payload),
      );
    } catch (_) {
      response = null;
    }
    if (mounted) {
      setState(() => saving = false);
      if (response?.statusCode == 201) {
        amount.clear();
        description.clear();
        widget.onSaved();
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(const SnackBar(content: Text('Movimiento guardado')));
      } else if (response == null || response.statusCode >= 500) {
        await queueSyncOperation({
          'idempotency_key': 'mobile-${DateTime.now().microsecondsSinceEpoch}',
          'operation_kind': 'transaction',
          'payload': payload,
        });
        amount.clear();
        description.clear();
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Guardado localmente; se sincronizará al recuperar conexión.',
            ),
          ),
        );
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('No se pudo guardar el movimiento')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final compatible = categories
        .where((item) => item['kind'] == kind)
        .toList();
    if (categoryId != null &&
        !compatible.any((item) => item['id'] == categoryId)) {
      categoryId = null;
    }
    return ListView(
      padding: const EdgeInsets.all(24),
      children: [
        Text(
          'Agregar transacción',
          style: Theme.of(context).textTheme.headlineMedium,
        ),
        const SizedBox(height: 20),
        if (loading)
          const Center(child: CircularProgressIndicator())
        else if (accounts.isEmpty)
          const Card(
            child: Padding(
              padding: EdgeInsets.all(24),
              child: Text('Crea una cuenta antes de registrar movimientos.'),
            ),
          )
        else ...[
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(
                value: 'expense',
                label: Text('Gasto'),
                icon: Icon(Icons.arrow_upward),
              ),
              ButtonSegment(
                value: 'income',
                label: Text('Ingreso'),
                icon: Icon(Icons.arrow_downward),
              ),
            ],
            selected: {kind},
            onSelectionChanged: (value) => setState(() {
              kind = value.first;
              categoryId = null;
            }),
          ),
          const SizedBox(height: 16),
          DropdownButtonFormField<String>(
            initialValue: accountId,
            decoration: const InputDecoration(labelText: 'Cuenta'),
            items: accounts
                .map(
                  (item) => DropdownMenuItem<String>(
                    value: item['id'] as String,
                    child: Text(
                      '${item['name']} · ${item['institution_name']}',
                    ),
                  ),
                )
                .toList(),
            onChanged: (value) => setState(() => accountId = value),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: amount,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            decoration: const InputDecoration(
              labelText: 'Valor COP',
              prefixText: '\$ ',
            ),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue: categoryId,
            decoration: const InputDecoration(labelText: 'Categoría opcional'),
            items: compatible
                .map(
                  (item) => DropdownMenuItem<String>(
                    value: item['id'] as String,
                    child: Text(item['name'] as String),
                  ),
                )
                .toList(),
            onChanged: (value) => setState(() => categoryId = value),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: description,
            decoration: const InputDecoration(labelText: 'Descripción'),
          ),
          const SizedBox(height: 20),
          FilledButton.icon(
            onPressed: saving ? null : _save,
            icon: const Icon(Icons.save_outlined),
            label: Text(saving ? 'Guardando…' : 'Guardar movimiento'),
          ),
        ],
      ],
    );
  }
}

class BudgetsPage extends StatefulWidget {
  final String token;
  const BudgetsPage({super.key, required this.token});
  @override
  State<BudgetsPage> createState() => _BudgetsPageState();
}

class _BudgetsPageState extends State<BudgetsPage> {
  List<dynamic> budgets = [];
  bool loading = true;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final response = await http.get(
      Uri.parse('$apiBase/budgets'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      setState(() {
        budgets = jsonDecode(response.body) as List<dynamic>;
        loading = false;
      });
    }
  }

  Future<void> _createBudget() async {
    final name = TextEditingController();
    final amount = TextEditingController();
    final created = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Nuevo presupuesto'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: name,
              decoration: const InputDecoration(labelText: 'Nombre'),
            ),
            TextField(
              controller: amount,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(
                labelText: 'Valor del periodo',
                prefixText: '\$ ',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () async {
              final now = DateTime.now().toUtc();
              final response = await http.post(
                Uri.parse('$apiBase/budgets'),
                headers: {
                  'Authorization': 'Bearer ${widget.token}',
                  'Content-Type': 'application/json',
                },
                body: jsonEncode({
                  'name': name.text.trim(),
                  'amount': amount.text.trim(),
                  'starts_on': now.toIso8601String(),
                  'ends_on': now
                      .add(const Duration(days: 31))
                      .toIso8601String(),
                }),
              );
              if (response.statusCode == 201 && dialogContext.mounted) {
                Navigator.pop(dialogContext, true);
              }
            },
            child: const Text('Crear'),
          ),
        ],
      ),
    );
    name.dispose();
    amount.dispose();
    if (created == true) _load();
  }

  @override
  Widget build(BuildContext context) {
    final content = loading
        ? <Widget>[const Center(child: CircularProgressIndicator())]
        : budgets.isEmpty
        ? <Widget>[
            const Card(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: Text('Crea tu primer presupuesto desde la API.'),
              ),
            ),
          ]
        : budgets.map(_budgetCard).toList();
    return Stack(
      children: [
        ListView(
          padding: const EdgeInsets.all(24),
          children: [
            Text(
              'Presupuestos',
              style: Theme.of(context).textTheme.headlineMedium,
            ),
            const SizedBox(height: 20),
            ...content,
          ],
        ),
        Positioned(
          right: 20,
          bottom: 20,
          child: FloatingActionButton.extended(
            onPressed: _createBudget,
            icon: const Icon(Icons.add),
            label: const Text('Presupuesto'),
          ),
        ),
      ],
    );
  }

  Widget _budgetCard(dynamic budget) {
    final percent = (budget['usage_percent'] as num?)?.toDouble() ?? 0;
    return Card(
      child: ListTile(
        title: Text(budget['name'] as String),
        subtitle: Text(
          "Usado: \$ ${budget['used_amount']} de \$ ${budget['amount']}",
        ),
        trailing: SizedBox(
          width: 90,
          child: LinearProgressIndicator(value: (percent / 100).clamp(0, 1)),
        ),
      ),
    );
  }
}

class ProfilePage extends StatefulWidget {
  final String token;
  final String name;
  const ProfilePage({super.key, required this.token, required this.name});
  @override
  State<ProfilePage> createState() => _ProfilePageState();
}

class _ProfilePageState extends State<ProfilePage> {
  bool hideBalances = false, loading = true, saving = false;
  String currency = 'COP';
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final response = await http.get(
      Uri.parse('$apiBase/users/me/settings'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      final data = jsonDecode(response.body);
      setState(() {
        hideBalances = data['hide_balances'] as bool;
        currency = data['currency'] as String;
        loading = false;
      });
    }
  }

  Future<void> _save() async {
    setState(() => saving = true);
    await http.put(
      Uri.parse('$apiBase/users/me/settings'),
      headers: {
        'Authorization': 'Bearer ${widget.token}',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({
        'currency': currency,
        'language': 'es-CO',
        'timezone': 'America/Bogota',
        'hide_balances': hideBalances,
      }),
    );
    if (mounted) setState(() => saving = false);
  }

  Future<void> _logout() async {
    await secureStorage.delete(key: 'access_token');
    await secureStorage.delete(key: 'refresh_token');
    await secureStorage.delete(key: 'user_name');
    if (mounted) context.go('/');
  }

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(24),
    children: [
      Text('Perfil', style: Theme.of(context).textTheme.headlineMedium),
      const SizedBox(height: 20),
      Card(
        child: ListTile(
          leading: const CircleAvatar(child: Icon(Icons.person_outline)),
          title: Text(widget.name),
          subtitle: const Text('Configuración personal'),
        ),
      ),
      const SizedBox(height: 12),
      OutlinedButton.icon(
        onPressed: _logout,
        icon: const Icon(Icons.logout),
        label: const Text('Cerrar sesión'),
      ),
      if (loading)
        const Center(child: CircularProgressIndicator())
      else
        Card(
          child: Column(
            children: [
              SwitchListTile(
                title: const Text('Ocultar saldos'),
                value: hideBalances,
                onChanged: (value) => setState(() => hideBalances = value),
              ),
              ListTile(
                title: const Text('Moneda'),
                trailing: DropdownButton<String>(
                  value: currency,
                  items: const [
                    DropdownMenuItem(value: 'COP', child: Text('COP')),
                    DropdownMenuItem(value: 'USD', child: Text('USD')),
                    DropdownMenuItem(value: 'EUR', child: Text('EUR')),
                  ],
                  onChanged: (value) =>
                      setState(() => currency = value ?? 'COP'),
                ),
              ),
              Padding(
                padding: const EdgeInsets.all(16),
                child: FilledButton(
                  onPressed: saving ? null : _save,
                  child: Text(saving ? 'Guardando…' : 'Guardar configuración'),
                ),
              ),
            ],
          ),
        ),
    ],
  );
}

class AccountsPage extends StatefulWidget {
  final String token;
  const AccountsPage({super.key, required this.token});
  @override
  State<AccountsPage> createState() => _AccountsPageState();
}

class _AccountsPageState extends State<AccountsPage> {
  List<dynamic> accounts = [];
  bool loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final response = await http.get(
      Uri.parse('$apiBase/accounts'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      setState(() {
        accounts = jsonDecode(response.body) as List<dynamic>;
        loading = false;
      });
    }
  }

  Future<void> _create() async {
    final name = TextEditingController();
    final balance = TextEditingController(text: '0');
    String institution = 'Bancolombia';
    String type = 'savings';
    final created = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: const Text('Nueva cuenta'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: name,
                  decoration: const InputDecoration(labelText: 'Nombre'),
                ),
                DropdownButtonFormField<String>(
                  initialValue: institution,
                  decoration: const InputDecoration(labelText: 'Entidad'),
                  items:
                      const [
                            'Bancolombia',
                            'Nequi',
                            'Daviplata',
                            'Nu',
                            'Davivienda',
                            'Otra',
                          ]
                          .map(
                            (item) => DropdownMenuItem(
                              value: item,
                              child: Text(item),
                            ),
                          )
                          .toList(),
                  onChanged: (value) =>
                      setDialogState(() => institution = value ?? institution),
                ),
                DropdownButtonFormField<String>(
                  initialValue: type,
                  decoration: const InputDecoration(labelText: 'Tipo'),
                  items: const [
                    DropdownMenuItem(value: 'cash', child: Text('Efectivo')),
                    DropdownMenuItem(value: 'savings', child: Text('Ahorros')),
                    DropdownMenuItem(
                      value: 'checking',
                      child: Text('Corriente'),
                    ),
                    DropdownMenuItem(
                      value: 'credit_card',
                      child: Text('Tarjeta'),
                    ),
                    DropdownMenuItem(value: 'wallet', child: Text('Billetera')),
                    DropdownMenuItem(
                      value: 'investment',
                      child: Text('Inversión'),
                    ),
                  ],
                  onChanged: (value) =>
                      setDialogState(() => type = value ?? type),
                ),
                TextField(
                  controller: balance,
                  keyboardType: const TextInputType.numberWithOptions(
                    decimal: true,
                  ),
                  decoration: const InputDecoration(
                    labelText: 'Saldo inicial',
                    prefixText: '\$ ',
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancelar'),
            ),
            FilledButton(
              onPressed: () async {
                final response = await http.post(
                  Uri.parse('$apiBase/accounts'),
                  headers: {
                    'Authorization': 'Bearer ${widget.token}',
                    'Content-Type': 'application/json',
                  },
                  body: jsonEncode({
                    'institution_name': institution,
                    'name': name.text.trim(),
                    'account_type': type,
                    'balance': balance.text,
                  }),
                );
                if (response.statusCode == 201 && dialogContext.mounted) {
                  Navigator.pop(dialogContext, true);
                }
              },
              child: const Text('Crear'),
            ),
          ],
        ),
      ),
    );
    name.dispose();
    balance.dispose();
    if (created == true) _load();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Cuentas financieras')),
    floatingActionButton: FloatingActionButton.extended(
      onPressed: _create,
      icon: const Icon(Icons.add),
      label: const Text('Cuenta'),
    ),
    body: loading
        ? const Center(child: CircularProgressIndicator())
        : accounts.isEmpty
        ? const Center(child: Text('Aún no tienes cuentas.'))
        : ListView.builder(
            padding: const EdgeInsets.all(20),
            itemCount: accounts.length,
            itemBuilder: (context, index) {
              final account = accounts[index];
              return Card(
                child: ListTile(
                  leading: const Icon(Icons.account_balance_wallet_outlined),
                  title: Text('${account['name']}'),
                  subtitle: Text(
                    '${account['institution_name']} · ${account['account_type']}',
                  ),
                  trailing: Text(
                    '\$ ${account['balance']} ${account['currency']}',
                  ),
                ),
              );
            },
          ),
  );
}

class TransferPage extends StatefulWidget {
  final String token;
  const TransferPage({super.key, required this.token});
  @override
  State<TransferPage> createState() => _TransferPageState();
}

class _TransferPageState extends State<TransferPage> {
  List<dynamic> accounts = [];
  String? sourceId, destinationId;
  final amount = TextEditingController();
  final description = TextEditingController(text: 'Transferencia');
  bool loading = true, saving = false;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final response = await http.get(
      Uri.parse('$apiBase/accounts'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      setState(() {
        accounts = jsonDecode(response.body) as List<dynamic>;
        loading = false;
      });
    }
  }

  Future<void> _save() async {
    if (sourceId == null ||
        destinationId == null ||
        amount.text.trim().isEmpty ||
        sourceId == destinationId) {
      return;
    }
    setState(() => saving = true);
    final response = await http.post(
      Uri.parse('$apiBase/transfers'),
      headers: {
        'Authorization': 'Bearer ${widget.token}',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({
        'source_account_id': sourceId,
        'destination_account_id': destinationId,
        'amount': amount.text.trim(),
        'description': description.text.trim(),
      }),
    );
    if (mounted) {
      setState(() => saving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            response.statusCode == 201
                ? 'Transferencia guardada'
                : 'No se pudo realizar la transferencia',
          ),
        ),
      );
      if (response.statusCode == 201) _load();
    }
  }

  @override
  void dispose() {
    amount.dispose();
    description.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Transferir entre cuentas')),
    body: loading
        ? const Center(child: CircularProgressIndicator())
        : ListView(
            padding: const EdgeInsets.all(24),
            children: [
              DropdownButtonFormField<String>(
                initialValue: sourceId,
                decoration: const InputDecoration(
                  labelText: 'Cuenta de origen',
                ),
                items: accounts
                    .map(
                      (item) => DropdownMenuItem<String>(
                        value: item['id'] as String,
                        child: Text('${item['name']} · ${item['balance']}'),
                      ),
                    )
                    .toList(),
                onChanged: (value) => setState(() => sourceId = value),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: destinationId,
                decoration: const InputDecoration(
                  labelText: 'Cuenta de destino',
                ),
                items: accounts
                    .map(
                      (item) => DropdownMenuItem<String>(
                        value: item['id'] as String,
                        child: Text('${item['name']}'),
                      ),
                    )
                    .toList(),
                onChanged: (value) => setState(() => destinationId = value),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: amount,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Valor',
                  prefixText: '\$ ',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: description,
                decoration: const InputDecoration(labelText: 'Descripción'),
              ),
              const SizedBox(height: 20),
              FilledButton.icon(
                onPressed: saving ? null : _save,
                icon: const Icon(Icons.swap_horiz),
                label: Text(saving ? 'Guardando…' : 'Transferir'),
              ),
            ],
          ),
  );
}

class GoalsPage extends StatefulWidget {
  final String token;
  const GoalsPage({super.key, required this.token});
  @override
  State<GoalsPage> createState() => _GoalsPageState();
}

class _GoalsPageState extends State<GoalsPage> {
  List<dynamic> goals = [];
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final response = await http.get(
      Uri.parse('$apiBase/goals'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      setState(() => goals = jsonDecode(response.body) as List<dynamic>);
    }
  }

  Future<void> _contribute(dynamic goal) async {
    final controller = TextEditingController();
    final amount = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text('Aportar a ${goal['name']}'),
        content: TextField(
          controller: controller,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(
            labelText: 'Valor',
            prefixText: '\$ ',
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialogContext, controller.text),
            child: const Text('Aportar'),
          ),
        ],
      ),
    );
    controller.dispose();
    if (amount == null || amount.isEmpty) return;
    await http.post(
      Uri.parse('$apiBase/goals/${goal['id']}/contributions'),
      headers: {
        'Authorization': 'Bearer ${widget.token}',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({'amount': amount}),
    );
    _load();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Metas de ahorro')),
    body: goals.isEmpty
        ? const Center(
            child: Text('Crea metas desde la API o tu próximo formulario.'),
          )
        : ListView(
            padding: const EdgeInsets.all(20),
            children: goals.map((goal) {
              final progress =
                  ((goal['progress_percent'] as num?)?.toDouble() ?? 0).clamp(
                    0,
                    100,
                  );
              return Card(
                child: ListTile(
                  title: Text('${goal['name']}'),
                  subtitle: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '\$ ${goal['saved_amount']} de \$ ${goal['target_amount']}',
                      ),
                      const SizedBox(height: 8),
                      LinearProgressIndicator(value: progress / 100),
                      Text('${progress.toStringAsFixed(1)}%'),
                    ],
                  ),
                  trailing: IconButton(
                    icon: const Icon(Icons.add_circle_outline),
                    onPressed: () => _contribute(goal),
                  ),
                ),
              );
            }).toList(),
          ),
  );
}

class DebtsPage extends StatefulWidget {
  final String token;
  const DebtsPage({super.key, required this.token});
  @override
  State<DebtsPage> createState() => _DebtsPageState();
}

class _DebtsPageState extends State<DebtsPage> {
  List<dynamic> debts = [];
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final response = await http.get(
      Uri.parse('$apiBase/debts'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      setState(() => debts = jsonDecode(response.body) as List<dynamic>);
    }
  }

  Future<void> _pay(dynamic debt) async {
    final controller = TextEditingController(
      text: '${debt['monthly_payment']}',
    );
    final amount = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text('Pagar a ${debt['creditor']}'),
        content: TextField(
          controller: controller,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: const InputDecoration(labelText: 'Valor'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialogContext, controller.text),
            child: const Text('Registrar'),
          ),
        ],
      ),
    );
    controller.dispose();
    if (amount == null) return;
    await http.post(
      Uri.parse('$apiBase/debts/${debt['id']}/payments'),
      headers: {
        'Authorization': 'Bearer ${widget.token}',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({'amount': amount}),
    );
    _load();
  }

  Future<void> _create() async {
    final creditor = TextEditingController();
    final initial = TextEditingController();
    final payment = TextEditingController();
    final rate = TextEditingController(text: '1');
    final installments = TextEditingController(text: '12');
    final created = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Nueva deuda'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: creditor,
                decoration: const InputDecoration(labelText: 'Acreedor'),
              ),
              TextField(
                controller: initial,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(labelText: 'Valor inicial'),
              ),
              TextField(
                controller: rate,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(labelText: 'Tasa mensual %'),
              ),
              TextField(
                controller: installments,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Cuotas'),
              ),
              TextField(
                controller: payment,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(labelText: 'Cuota mensual'),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () async {
              final now = DateTime.now().toUtc();
              final response = await http.post(
                Uri.parse('$apiBase/debts'),
                headers: {
                  'Authorization': 'Bearer ${widget.token}',
                  'Content-Type': 'application/json',
                },
                body: jsonEncode({
                  'creditor': creditor.text.trim(),
                  'debt_type': 'personal',
                  'initial_amount': initial.text.trim(),
                  'monthly_rate_percent': rate.text.trim(),
                  'installments': int.tryParse(installments.text) ?? 12,
                  'start_date': now.toIso8601String(),
                  'due_date': now
                      .add(const Duration(days: 30))
                      .toIso8601String(),
                  'monthly_payment': payment.text.trim(),
                }),
              );
              if (response.statusCode == 201 && dialogContext.mounted) {
                Navigator.pop(dialogContext, true);
              }
            },
            child: const Text('Crear'),
          ),
        ],
      ),
    );
    creditor.dispose();
    initial.dispose();
    payment.dispose();
    rate.dispose();
    installments.dispose();
    if (created == true) _load();
  }

  @override
  Widget build(BuildContext context) {
    if (debts.isEmpty) {
      return Scaffold(
        appBar: AppBar(title: const Text('Deudas y créditos')),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: _create,
          icon: const Icon(Icons.add),
          label: const Text('Deuda'),
        ),
        body: const Center(child: Text('No tienes deudas activas.')),
      );
    }
    return Scaffold(
      appBar: AppBar(title: const Text('Deudas y créditos')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _create,
        icon: const Icon(Icons.add),
        label: const Text('Deuda'),
      ),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: debts
            .map(
              (debt) => Card(
                child: ListTile(
                  title: Text('${debt['creditor']}'),
                  subtitle: Text(
                    '${debt['debt_type']} · Tasa EA ${debt['annual_effective_rate_percent']}%\nSaldo: \$ ${debt['outstanding_amount']}',
                  ),
                  trailing: IconButton(
                    icon: const Icon(Icons.payments_outlined),
                    onPressed: () => _pay(debt),
                  ),
                ),
              ),
            )
            .toList(),
      ),
    );
  }
}

class CalendarPage extends StatefulWidget {
  final String token;
  const CalendarPage({super.key, required this.token});
  @override
  State<CalendarPage> createState() => _CalendarPageState();
}

class _CalendarPageState extends State<CalendarPage> {
  List<dynamic> events = [];
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final response = await http.get(
      Uri.parse('$apiBase/calendar'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      setState(() => events = jsonDecode(response.body) as List<dynamic>);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Calendario financiero')),
    body: events.isEmpty
        ? const Center(child: Text('No hay próximos eventos.'))
        : ListView.builder(
            padding: const EdgeInsets.all(20),
            itemCount: events.length,
            itemBuilder: (context, index) {
              final event = events[index];
              return Card(
                child: ListTile(
                  leading: const Icon(Icons.event_outlined),
                  title: Text('${event['title']}'),
                  subtitle: Text('${event['kind']} · ${event['due_at']}'),
                  trailing: event['amount'] == null
                      ? null
                      : Text('\$ ${event['amount']}'),
                ),
              );
            },
          ),
  );
}

class SubscriptionsPage extends StatefulWidget {
  final String token;
  const SubscriptionsPage({super.key, required this.token});
  @override
  State<SubscriptionsPage> createState() => _SubscriptionsPageState();
}

class _SubscriptionsPageState extends State<SubscriptionsPage> {
  List<dynamic> subscriptions = [];
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final response = await http.get(
      Uri.parse('$apiBase/subscriptions'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      setState(
        () => subscriptions = jsonDecode(response.body) as List<dynamic>,
      );
    }
  }

  Future<void> _create() async {
    final name = TextEditingController();
    final amount = TextEditingController();
    final created = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Nueva suscripción'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: name,
              decoration: const InputDecoration(labelText: 'Servicio'),
            ),
            TextField(
              controller: amount,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              decoration: const InputDecoration(
                labelText: 'Costo',
                prefixText: '\$ ',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () async {
              final response = await http.post(
                Uri.parse('$apiBase/subscriptions'),
                headers: {
                  'Authorization': 'Bearer ${widget.token}',
                  'Content-Type': 'application/json',
                },
                body: jsonEncode({
                  'name': name.text.trim(),
                  'amount': amount.text.trim(),
                  'frequency': 'monthly',
                  'next_renewal': DateTime.now()
                      .toUtc()
                      .add(const Duration(days: 30))
                      .toIso8601String(),
                }),
              );
              if (response.statusCode == 201 && dialogContext.mounted) {
                Navigator.pop(dialogContext, true);
              }
            },
            child: const Text('Crear'),
          ),
        ],
      ),
    );
    name.dispose();
    amount.dispose();
    if (created == true) _load();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Suscripciones')),
    floatingActionButton: FloatingActionButton.extended(
      onPressed: _create,
      icon: const Icon(Icons.add),
      label: const Text('Suscripción'),
    ),
    body: subscriptions.isEmpty
        ? const Center(child: Text('No tienes suscripciones activas.'))
        : ListView(
            padding: const EdgeInsets.all(20),
            children: subscriptions
                .map(
                  (item) => Card(
                    child: ListTile(
                      leading: const Icon(Icons.autorenew),
                      title: Text('${item['name']}'),
                      subtitle: Text('Renueva: ${item['next_renewal']}'),
                      trailing: Text('\$ ${item['amount']}'),
                    ),
                  ),
                )
                .toList(),
          ),
  );
}

class DataToolsPage extends StatefulWidget {
  final String token;
  const DataToolsPage({super.key, required this.token});
  @override
  State<DataToolsPage> createState() => _DataToolsPageState();
}

class _DataToolsPageState extends State<DataToolsPage> {
  final csv = TextEditingController();
  List<dynamic> accounts = [];
  String status = 'Selecciona un recibo o pega un CSV para previsualizarlo.';
  @override
  void initState() {
    super.initState();
    _loadAccounts();
  }

  Future<void> _loadAccounts() async {
    final response = await http.get(
      Uri.parse('$apiBase/accounts'),
      headers: {'Authorization': 'Bearer ${widget.token}'},
    );
    if (mounted && response.statusCode == 200) {
      setState(() => accounts = jsonDecode(response.body) as List<dynamic>);
    }
  }

  Future<void> _scanReceipt() async {
    final result = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['jpg', 'jpeg', 'png', 'pdf'],
    );
    if (result.isEmpty) return;
    final file = result.single;
    final bytes = await file.readAsBytes();
    final request = http.MultipartRequest(
      'POST',
      Uri.parse('$apiBase/receipts/scan'),
    );
    request.headers['Authorization'] = 'Bearer ${widget.token}';
    request.files.add(
      http.MultipartFile.fromBytes('file', bytes, filename: file.name),
    );
    final response = await request.send();
    final body = await response.stream.bytesToString();
    if (!mounted) return;
    if (response.statusCode != 201) {
      setState(() => status = 'No se pudo procesar el recibo.');
      return;
    }
    final receipt = jsonDecode(body) as Map<String, dynamic>;
    await _reviewReceipt(receipt);
  }

  Future<void> _reviewReceipt(Map<String, dynamic> receipt) async {
    if (accounts.isEmpty) {
      setState(() => status = 'Crea una cuenta antes de confirmar el recibo.');
      return;
    }
    String? accountId = accounts.first['id'] as String;
    final description = TextEditingController(
      text: receipt['merchant_name'] as String? ?? 'Compra con recibo',
    );
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: const Text('Revisar recibo'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('\$ ${receipt['total_amount'] ?? 'indicar manualmente'}'),
                const SizedBox(height: 8),
                Text(
                  (receipt['raw_text'] as String? ?? '').trim(),
                  maxLines: 8,
                  overflow: TextOverflow.ellipsis,
                ),
                DropdownButtonFormField<String>(
                  initialValue: accountId,
                  decoration: const InputDecoration(labelText: 'Cuenta'),
                  items: accounts
                      .map(
                        (item) => DropdownMenuItem<String>(
                          value: item['id'] as String,
                          child: Text('${item['name']}'),
                        ),
                      )
                      .toList(),
                  onChanged: (value) => setDialogState(() => accountId = value),
                ),
                TextField(
                  controller: description,
                  decoration: const InputDecoration(labelText: 'Descripción'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('Cancelar'),
            ),
            FilledButton(
              onPressed: () async {
                final response = await http.post(
                  Uri.parse('$apiBase/receipts/${receipt['id']}/confirm'),
                  headers: {
                    'Authorization': 'Bearer ${widget.token}',
                    'Content-Type': 'application/json',
                  },
                  body: jsonEncode({
                    'account_id': accountId,
                    'description': description.text.trim(),
                  }),
                );
                if (response.statusCode == 201 && dialogContext.mounted) {
                  Navigator.pop(dialogContext, true);
                }
              },
              child: const Text('Confirmar movimiento'),
            ),
          ],
        ),
      ),
    );
    description.dispose();
    if (mounted) {
      setState(
        () => status = confirmed == true
            ? 'Recibo confirmado como movimiento.'
            : 'Recibo conservado para revisión.',
      );
    }
  }

  Future<void> _previewCsv() async {
    if (csv.text.trim().isEmpty) return;
    final response = await http.post(
      Uri.parse('$apiBase/imports/csv/preview'),
      headers: {
        'Authorization': 'Bearer ${widget.token}',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({'csv_data': csv.text}),
    );
    if (!mounted) return;
    if (response.statusCode == 201) {
      final data = jsonDecode(response.body);
      setState(
        () => status =
            'Vista previa: ${data['valid_rows']} válidas, ${data['duplicate_rows']} duplicadas. Batch listo para confirmar desde la API.',
      );
    } else {
      setState(() => status = 'CSV inválido.');
    }
  }

  @override
  void dispose() {
    csv.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Recibos e importación')),
    body: ListView(
      padding: const EdgeInsets.all(24),
      children: [
        FilledButton.icon(
          onPressed: _scanReceipt,
          icon: const Icon(Icons.document_scanner_outlined),
          label: const Text('Escanear recibo'),
        ),
        const SizedBox(height: 24),
        Text('Importar CSV', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 8),
        TextField(
          controller: csv,
          minLines: 5,
          maxLines: 10,
          decoration: const InputDecoration(
            hintText: 'account_id,kind,amount,description,occurred_at',
            border: OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: _previewCsv,
          icon: const Icon(Icons.preview_outlined),
          label: const Text('Previsualizar CSV'),
        ),
        const SizedBox(height: 20),
        Text(status),
      ],
    ),
  );
}

class ReportsPage extends StatelessWidget {
  final String token;
  const ReportsPage({super.key, required this.token});
  Future<void> _download(BuildContext context, String format) async {
    final response = await http.get(
      Uri.parse('$apiBase/reports/transactions.$format'),
      headers: {'Authorization': 'Bearer $token'},
    );
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          response.statusCode == 200
              ? 'Reporte $format generado correctamente.'
              : 'No se pudo generar el reporte.',
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Reportes financieros')),
    body: ListView(
      padding: const EdgeInsets.all(24),
      children: [
        const Text('Exporta tus movimientos con los filtros actuales.'),
        const SizedBox(height: 20),
        FilledButton.icon(
          onPressed: () => _download(context, 'csv'),
          icon: const Icon(Icons.table_chart_outlined),
          label: const Text('Generar CSV'),
        ),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: () => _download(context, 'xlsx'),
          icon: const Icon(Icons.grid_on),
          label: const Text('Generar Excel'),
        ),
        const SizedBox(height: 12),
        FilledButton.icon(
          onPressed: () => _download(context, 'pdf'),
          icon: const Icon(Icons.picture_as_pdf_outlined),
          label: const Text('Generar PDF'),
        ),
      ],
    ),
  );
}

class AiPage extends StatefulWidget {
  final String token;
  const AiPage({super.key, required this.token});
  @override
  State<AiPage> createState() => _AiPageState();
}

class _AiPageState extends State<AiPage> {
  final question = TextEditingController();
  final messages = <Map<String, String>>[];
  String? conversationId;
  bool loading = false;
  Future<void> _ask() async {
    if (question.text.trim().isEmpty) return;
    final text = question.text.trim();
    question.clear();
    setState(() {
      loading = true;
      messages.add({'role': 'user', 'content': text});
    });
    final response = await http.post(
      Uri.parse('$apiBase/ai/ask'),
      headers: {
        'Authorization': 'Bearer ${widget.token}',
        'Content-Type': 'application/json',
      },
      body: jsonEncode({
        'question': text,
        if (conversationId != null) 'conversation_id': conversationId,
      }),
    );
    if (mounted && response.statusCode == 200) {
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      setState(() {
        conversationId = data['conversation_id'] as String?;
        messages.add({
          'role': 'assistant',
          'content': data['answer'] as String,
        });
        loading = false;
      });
    } else if (mounted) {
      setState(() => loading = false);
    }
  }

  @override
  void dispose() {
    question.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('FinTrack AI')),
    body: Column(
      children: [
        Expanded(
          child: messages.isEmpty
              ? const Center(
                  child: Text('Pregunta sobre tus gastos, metas o deudas.'),
                )
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: messages.length,
                  itemBuilder: (context, index) {
                    final item = messages[index];
                    return Align(
                      alignment: item['role'] == 'user'
                          ? Alignment.centerRight
                          : Alignment.centerLeft,
                      child: Card(
                        color: item['role'] == 'user'
                            ? Theme.of(context).colorScheme.primaryContainer
                            : null,
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Text(item['content']!),
                        ),
                      ),
                    );
                  },
                ),
        ),
        SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: question,
                    textInputAction: TextInputAction.send,
                    onSubmitted: (_) => _ask(),
                    decoration: const InputDecoration(
                      labelText: 'Escribe tu pregunta',
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton(
                  onPressed: loading ? null : _ask,
                  icon: const Icon(Icons.send),
                ),
              ],
            ),
          ),
        ),
      ],
    ),
  );
}
