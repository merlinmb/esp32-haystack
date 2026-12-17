import 'dart:convert';

import 'package:flutter_settings_screens/flutter_settings_screens.dart';
import 'package:http/http.dart' as http;
import 'package:logger/logger.dart';
import 'package:macless_haystack/accessory/accessory_model.dart';
import 'package:macless_haystack/findMy/find_my_controller.dart';
import 'package:macless_haystack/preferences/user_preferences_model.dart';

/// Keeps the endpoint's device registry in sync with the devices stored in
/// the browser. The endpoint uses that registry for the external location API.
class DeviceSync {
  static final logger = Logger(
    printer: PrettyPrinter(methodCount: 0),
  );

  static Future<bool> syncDevices(Iterable<Accessory> accessories) async {
    try {
      final payload = <Map<String, dynamic>>[];
      for (final accessory in accessories) {
        final keyPair =
            await FindMyController.getKeyPair(accessory.hashedPublicKey);
        final additionalPrivateKeys = <String>[];
        for (final hashedKey in accessory.additionalKeys) {
          final additionalKeyPair =
              await FindMyController.getKeyPair(hashedKey);
          additionalPrivateKeys.add(additionalKeyPair.getBase64PrivateKey());
        }
        payload.add({
          'id': accessory.id,
          'name': accessory.name,
          'privateKey': keyPair.getBase64PrivateKey(),
          'additionalKeys': additionalPrivateKeys,
          'isActive': accessory.isActive,
        });
      }

      final response = await http.put(
        Uri.parse('${_baseUrl()}/api/devices'),
        headers: _headers(),
        body: jsonEncode(payload),
      );
      if (response.statusCode < 200 || response.statusCode >= 300) {
        logger.w(
            'Device sync failed with status ${response.statusCode}: ${response.body}');
        return false;
      }
      return true;
    } catch (error, stackTrace) {
      logger.w('Device sync failed', error: error, stackTrace: stackTrace);
      return false;
    }
  }

  /// Fetches the endpoint's device registry, private keys included, so this
  /// browser can show devices registered from another one. Returns null when
  /// the endpoint is unreachable or rejects the configured credentials.
  static Future<List<Map<String, dynamic>>?> fetchDevices() async {
    try {
      final response = await http.get(
        Uri.parse('${_baseUrl()}/api/devices/export'),
        headers: _headers(),
      );
      if (response.statusCode < 200 || response.statusCode >= 300) {
        logger.w(
            'Device fetch failed with status ${response.statusCode}: ${response.body}');
        return null;
      }
      final devices = jsonDecode(response.body)['devices'] as List<dynamic>;
      return devices.cast<Map<String, dynamic>>();
    } catch (error, stackTrace) {
      logger.w('Device fetch failed', error: error, stackTrace: stackTrace);
      return null;
    }
  }

  static String _baseUrl() {
    final configuredUrl = Settings.getValue<String>(endpointUrl);
    return (configuredUrl == null || configuredUrl.trim().isEmpty
            ? defaultEndpointUrl()
            : configuredUrl)
        .trim()
        .replaceAll(RegExp(r'/+$'), '');
  }

  static Map<String, String> _headers() {
    final user =
        Settings.getValue<String>(endpointUser, defaultValue: '') ?? '';
    final pass =
        Settings.getValue<String>(endpointPass, defaultValue: '') ?? '';
    final apiKey =
        Settings.getValue<String>(endpointApiKey, defaultValue: '') ?? '';

    final headers = <String, String>{'Content-Type': 'application/json'};
    if (user.trim().isNotEmpty || pass.trim().isNotEmpty) {
      headers['Authorization'] =
          'Basic ${base64.encode(utf8.encode("$user:$pass"))}';
    }
    if (apiKey.trim().isNotEmpty) {
      headers['X-API-Key'] = apiKey.trim();
    }
    return headers;
  }
}
