import 'package:flutter/material.dart';

class AccessoryIcon extends StatelessWidget {
  /// The icon to display.
  final IconData icon;
  /// The color of the surrounding ring.
  final Color color;
  /// The size of the icon.
  final double size;

  /// Displays the icon in a colored ring.
  ///
  /// The default size can be adjusted by setting the [size] parameter.
  const AccessoryIcon({
    super.key,
    this.icon = Icons.help,
    this.color = Colors.grey,
    this.size = 24,
  });

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Container(
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.16),
        shape: BoxShape.circle,
        border: Border.all(width: size / 10, color: color.withValues(alpha: 0.7)),
      ),
      padding: EdgeInsets.all(size / 8),
      child: Icon(
        icon,
        size: size,
        color: colors.onSurface,
      ),
    );
  }
}
