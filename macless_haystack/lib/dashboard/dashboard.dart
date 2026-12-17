import 'package:flutter/material.dart';
import 'package:flutter_settings_screens/flutter_settings_screens.dart';
import 'package:logger/logger.dart';
import 'package:macless_haystack/item_management/refresh_action.dart';
import 'package:provider/provider.dart';
import 'package:macless_haystack/accessory/accessory_registry.dart';
import 'package:macless_haystack/dashboard/accessory_map_list_vert.dart';
import 'package:macless_haystack/item_management/item_management.dart';
import 'package:macless_haystack/item_management/new_item_action.dart';
import 'package:macless_haystack/location/location_model.dart';
import 'package:macless_haystack/preferences/preferences_page.dart';
import 'package:macless_haystack/preferences/user_preferences_model.dart';

import '../accessory/accessory_model.dart';

class Dashboard extends StatefulWidget {
  /// Displays the layout for the app.
  ///
  /// Uses a bottom tab bar on narrow screens and a navigation rail on wide
  /// screens such as the self-hosted web frontend.
  const Dashboard({super.key});

  @override
  State<StatefulWidget> createState() {
    return _DashboardState();
  }
}

class _DashboardState extends State<Dashboard> {
  /// A list of the tabs displayed in the navigation.
  late final List<Map<String, dynamic>> _tabs = [
    {
      'title': 'My Accessories',
      'body': (ctx) => AccessoryMapListVertical(
            loadLocationUpdates: loadLocationUpdates,
            saveOrderUpdatesCallback: saveAccessories,
          ),
      'icon': Icons.map_rounded,
      'selectedIcon': Icons.map,
      'label': 'Map',
      'actionButton': (ctx) => RefreshAction(
            callback: () async {
              await loadLocationUpdates(null);
            },
          ),
    },
    {
      'title': 'My Accessories',
      'body': (ctx) => const KeyManagement(),
      'icon': Icons.style_outlined,
      'selectedIcon': Icons.style,
      'label': 'Accessories',
      'actionButton': (ctx) => const NewKeyAction(),
    },
  ];

  @override
  void initState() {
    super.initState();

    // Initialize models and preferences
    var userPreferences = Provider.of<UserPreferences>(context, listen: false);
    var locationModel = Provider.of<LocationModel>(context, listen: false);
    var locationPreferenceKnown =
        userPreferences.locationPreferenceKnown ?? false;
    var locationAccessWanted = userPreferences.locationAccessWanted ?? false;
    if (!locationPreferenceKnown || locationAccessWanted) {
      locationModel.requestLocationUpdates();
    }
    // Load new location reports on app start
    if (Settings.getValue<bool>(fetchLocationOnStartupKey,
        defaultValue: true)!) {
      loadLocationUpdates(null);
    }
  }

  var logger = Logger(
    printer: PrettyPrinter(),
  );

  /// Fetch location updates for all accessories.
  Future<void> loadLocationUpdates(Accessory? accessory) async {
    var accessoryRegistry =
        Provider.of<AccessoryRegistry>(context, listen: false);
    var inactive = 0;
    Iterable<Accessory> accessories;
    if (accessory == null) {
      // Pick up devices registered from other browsers.
      await accessoryRegistry.importDevicesFromEndpoint();
      accessories = accessoryRegistry.accessories;
      inactive = accessories.where((a) => !a.isActive).length;
    } else {
      accessories = [accessory];
    }
    try {
      var count = await accessoryRegistry
          .loadLocationReports(accessories.where((a) => a.isActive));
      if (mounted && accessories.isNotEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            backgroundColor: Theme.of(context).colorScheme.primary,
            content: Text(
              'Fetched $count location(s).${inactive > 0 ? '$inactive inactive accessories skipped' : ''}',
              style: TextStyle(
                color: Theme.of(context).colorScheme.onPrimary,
              ),
            ),
          ),
        );
      }
    } catch (e, stacktrace) {
      logger.e('Error on fetching', error: e, stackTrace: stacktrace);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            backgroundColor: Theme.of(context).colorScheme.error,
            content: Text(
              'Could not find location reports. Try again later. Error: ${e.toString()}',
              style: TextStyle(
                color: Theme.of(context).colorScheme.onError,
              ),
            ),
          ),
        );
      }
    }
  }

  /// The selected tab index.
  int _selectedIndex = 0;

  /// Updates the currently displayed tab to [index].
  void _onItemTapped(int index) {
    setState(() {
      _selectedIndex = index;
    });
  }

  Widget _brandTitle(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 34,
          height: 34,
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [colors.primary, colors.tertiary],
            ),
            borderRadius: BorderRadius.circular(11),
          ),
          child: Icon(
            Icons.location_on_rounded,
            size: 20,
            color: colors.onPrimary,
          ),
        ),
        const SizedBox(width: 10),
        const Flexible(
          child: Text(
            'Haystack',
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    final isWide = MediaQuery.sizeOf(context).width >= 900;
    final colors = Theme.of(context).colorScheme;
    final tabs = _tabs
        .map((tab) => NavigationDestination(
              icon: Icon(tab['icon'] as IconData),
              selectedIcon: Icon(tab['selectedIcon'] as IconData),
              label: tab['label'] as String,
            ))
        .toList();

    final appBar = AppBar(
      title: _brandTitle(context),
      actions: <Widget>[
        Padding(
          padding: const EdgeInsets.only(right: 8),
          child: IconButton(
            tooltip: 'Settings',
            style: IconButton.styleFrom(
              backgroundColor: colors.surfaceContainerHighest.withValues(alpha: 0.6),
              foregroundColor: colors.onSurfaceVariant,
            ),
            onPressed: () {
              Navigator.push(
                context,
                MaterialPageRoute(
                    builder: (context) => const PreferencesPage()),
              );
            },
            icon: const Icon(Icons.settings_rounded),
          ),
        ),
      ],
    );

    if (isWide) {
      return Scaffold(
        appBar: appBar,
        body: Row(
          children: [
            NavigationRail(
              selectedIndex: _selectedIndex,
              onDestinationSelected: _onItemTapped,
              labelType: NavigationRailLabelType.all,
              groupAlignment: -0.9,
              backgroundColor: colors.surface,
              indicatorColor: colors.primaryContainer,
              leading: const SizedBox(height: 8),
              destinations: _tabs
                  .map((tab) => NavigationRailDestination(
                        icon: Icon(tab['icon'] as IconData),
                        selectedIcon: Icon(tab['selectedIcon'] as IconData),
                        label: Text(tab['label'] as String),
                      ))
                  .toList(),
            ),
            VerticalDivider(
              width: 1,
              thickness: 1,
              color: colors.outlineVariant.withValues(alpha: 0.45),
            ),
            Expanded(child: _tabs[_selectedIndex]['body'](context)),
          ],
        ),
        floatingActionButton:
            _tabs[_selectedIndex]['actionButton']?.call(context),
        floatingActionButtonLocation: FloatingActionButtonLocation.endFloat,
      );
    }

    return Scaffold(
      appBar: appBar,
      body: _tabs[_selectedIndex]['body'](context),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _selectedIndex,
        onDestinationSelected: _onItemTapped,
        destinations: tabs,
      ),
      floatingActionButton: _tabs[_selectedIndex]['actionButton']?.call(context),
      floatingActionButtonLocation: FloatingActionButtonLocation.endDocked,
    );
  }

  Future<void> saveAccessories(List<Accessory> accessories) async {
    var accessoryRegistry =
        Provider.of<AccessoryRegistry>(context, listen: false);
    accessoryRegistry.saveOrderUpdates(accessories);
  }
}
