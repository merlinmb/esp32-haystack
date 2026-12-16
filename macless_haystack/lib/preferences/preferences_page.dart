import 'package:flutter/material.dart';
import 'package:macless_haystack/accessory/accessory_registry.dart';
import 'package:macless_haystack/build_info.dart';
import 'package:macless_haystack/findMy/device_sync.dart';
import 'package:macless_haystack/location/location_model.dart';
import 'package:macless_haystack/preferences/user_preferences_model.dart';
import 'package:provider/provider.dart';
import 'package:flutter_settings_screens/flutter_settings_screens.dart';

class PreferencesPage extends StatefulWidget {
  /// Displays this preferences page with information about the app.
  const PreferencesPage({super.key});

  @override
  State<StatefulWidget> createState() {
    return _PreferencesPageState();
  }
}

class _PreferencesPageState extends State<PreferencesPage> {
  bool _syncing = false;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Settings'),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
        children: <Widget>[
          _SettingsSection(
            title: 'Location',
            children: <Widget>[
              getLocationTile(),
              getFetchOnStartupTile(),
              getNumberofDaysTile(),
            ],
          ),
          _SettingsSection(
            title: 'Endpoint',
            children: <Widget>[
              getUrlTile(),
              getUserTile(),
              getPassTile(),
              getApiKeyTile(),
            ],
          ),
          _SettingsSection(
            title: 'External API',
            children: <Widget>[
              getSyncDevicesTile(),
              ListTile(
                leading: const Icon(Icons.sync),
                title: const Text('Sync devices now'),
                subtitle: const Text(
                    'Uploads this device list to the self-hosted endpoint'),
                trailing: _syncing
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.cloud_upload_outlined),
                onTap: _syncing ? null : _syncNow,
              ),
            ],
          ),
          _SettingsSection(
            title: 'About',
            children: <Widget>[
              ListTile(
                title: getAbout(),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Future<void> _syncNow() async {
    setState(() {
      _syncing = true;
    });
    final registry = Provider.of<AccessoryRegistry>(context, listen: false);
    final success =
        await DeviceSync.syncDevices(registry.accessories);
    if (!mounted) {
      return;
    }
    setState(() {
      _syncing = false;
    });
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          success
              ? 'Devices synced to the external API.'
              : 'Sync failed. Check the endpoint URL, credentials, and API key.',
        ),
      ),
    );
  }

  SwitchSettingsTile getLocationTile() {
    return SwitchSettingsTile(
      settingKey: locationAccessWantedKey,
      title: 'Show this devices location',
      onChange: (showLocation) {
        var userPreferences =
            Provider.of<UserPreferences>(context, listen: false);
        userPreferences.setLocationPreference(showLocation);

        var locationModel = Provider.of<LocationModel>(context, listen: false);
        if (showLocation) {
          locationModel.requestLocationUpdates();
        } else {
          locationModel.cancelLocationUpdates();
        }
      },
    );
  }

  DropDownSettingsTile<int> getNumberofDaysTile() {
    return const DropDownSettingsTile<int>(
      title: 'Number of days to fetch location',
      settingKey: numberOfDaysToFetch,
      values: <int, String>{
        0: "latest location only",
        1: "1",
        2: "2",
        3: "3",
        4: "4",
        5: "5",
        6: "6",
        7: "7",
      },
      selected: 7,
    );
  }

  TextInputSettingsTile getUrlTile() {
    return TextInputSettingsTile(
      initialValue: defaultEndpointUrl(),
      settingKey: endpointUrl,
      title: 'Url to macless haystack endpoint',
      validator: (String? url) {
        if (url != null &&
            url.startsWith(RegExp('http[s]?://', caseSensitive: false))) {
          return null;
        }
        return "Invalid Url";
      },
    );
  }

  TextInputSettingsTile getUserTile() {
    return const TextInputSettingsTile(
      initialValue: '',
      settingKey: endpointUser,
      title: 'Username for endpoint',
    );
  }

  TextInputSettingsTile getPassTile() {
    return const TextInputSettingsTile(
      obscureText: true,
      initialValue: '',
      settingKey: endpointPass,
      title: 'Password for endpoint',
    );
  }

  TextInputSettingsTile getApiKeyTile() {
    return const TextInputSettingsTile(
      obscureText: true,
      initialValue: '',
      settingKey: endpointApiKey,
      title: 'External API key (optional)',
    );
  }

  SwitchSettingsTile getSyncDevicesTile() {
    return const SwitchSettingsTile(
      settingKey: syncDevicesKey,
      defaultValue: true,
      title: 'Sync devices for external API',
      subtitle: 'Required to query locations by device name or id',
    );
  }

  TextButton getAbout() {
    return TextButton(
        style: ButtonStyle(
            padding:
                WidgetStateProperty.all<EdgeInsets>(const EdgeInsets.all(10)),
            foregroundColor: WidgetStateProperty.resolveWith<Color?>(
              (Set<WidgetState> states) {
                return Theme.of(context).colorScheme.onPrimary;
              },
            ),
            backgroundColor: WidgetStateProperty.resolveWith<Color?>(
              (Set<WidgetState> states) {
                return Theme.of(context).colorScheme.primary;
              },
            )),
        child: const Text('About'),
        onPressed: () => showAboutDialog(
              context: context,
              applicationVersion: appBuildInfo,
            ));
  }

  SwitchSettingsTile getFetchOnStartupTile() {
    return const SwitchSettingsTile(
      settingKey: fetchLocationOnStartupKey,
      defaultValue: true,
      title: 'Fetch locations on startup',
    );
  }
}

class _SettingsSection extends StatelessWidget {
  final String title;
  final List<Widget> children;

  const _SettingsSection({
    required this.title,
    required this.children,
  });

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
            child: Text(
              title.toUpperCase(),
              style: Theme.of(context).textTheme.labelMedium?.copyWith(
                    color: colors.primary,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 1.1,
                  ),
            ),
          ),
          Card(
            margin: EdgeInsets.zero,
            child: ClipRRect(
              borderRadius: BorderRadius.circular(20),
              child: Column(children: children),
            ),
          ),
        ],
      ),
    );
  }
}
