import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

const introductionShownKey = 'INTRODUCTION_SHOWN';
const locationPreferenceKnownKey = 'LOCATION_PREFERENCE_KNOWN';
const locationAccessWantedKey = 'LOCATION_PREFERENCE_WANTED';
const fetchLocationOnStartupKey = 'FETCH_LOCATION_ON_STARTUP';
const endpointUrl = 'HAYSTACK_URL';
const String endpointUser = 'HAYSTACK_USER';
const String endpointPass = 'HAYSTACK_PASS';
const String endpointApiKey = 'HAYSTACK_API_KEY';
const String syncDevicesKey = 'SYNC_DEVICES_TO_ENDPOINT';
const String numberOfDaysToFetch = 'NUMBER_OF_DAYS';

const String _configuredEndpointUrl = String.fromEnvironment('ENDPOINT_URL');

/// Default endpoint URL. Self-hosted web builds talk to the endpoint through
/// the same origin under `/endpoint`; override with the ENDPOINT_URL define.
String defaultEndpointUrl() {
  if (_configuredEndpointUrl.isNotEmpty) {
    return _configuredEndpointUrl;
  }
  if (kIsWeb && (Uri.base.scheme == 'http' || Uri.base.scheme == 'https')) {
    return '${Uri.base.origin}/endpoint';
  }
  return 'http://localhost:6176';
}

class UserPreferences extends ChangeNotifier {
  /// If these settings are initialized.
  bool initialized = false;

  /// The shared preferences storage.
  SharedPreferences? _prefs;

  /// Manages information about the users preferences.
  UserPreferences() {
    _initializeAsync();
  }

  /// Initialize shared preferences access
  void _initializeAsync() async {
    _prefs = await SharedPreferences.getInstance();

    // For Debugging:
    // await prefs.clear();

    initialized = true;
    notifyListeners();
  }

  /// Returns if the introduction should be shown.
  bool? shouldShowIntroduction() {
    if (_prefs == null) {
      return null;
    } else {
      if (!_prefs!.containsKey(introductionShownKey)) {
        return true; // Initial start of the app
      }
      return _prefs?.getBool(introductionShownKey);
    }
  }

  /// Returns if the user's locaiton preference is known.
  bool? get locationPreferenceKnown {
    return _prefs?.getBool(locationPreferenceKnownKey) ?? false;
  }

  /// Returns if the user desires location access.
  bool? get locationAccessWanted {
    return _prefs?.getBool(locationAccessWantedKey);
  }

  /// Updates the location access preference of the user.
  Future<bool> setLocationPreference(bool locationAccessWanted) async {
    _prefs ??= await SharedPreferences.getInstance();
    var success = await _prefs!.setBool(locationPreferenceKnownKey, true);
    if (!success) {
      return Future.value(false);
    } else {
      var result =
          await _prefs!.setBool(locationAccessWantedKey, locationAccessWanted);
      notifyListeners();
      return result;
    }
  }
}
