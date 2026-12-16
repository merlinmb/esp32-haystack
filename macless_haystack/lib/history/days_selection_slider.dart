import 'package:flutter/material.dart';

class DaysSelectionSlider extends StatefulWidget {
  /// The number of days currently selected.
  final double numberOfDays;

  /// A callback listening for value changes.
  final ValueChanged<double> onChanged;

  /// Display a slider that allows to define how many days to go back
  /// (range 1 to 7).
  const DaysSelectionSlider({
    super.key,
    required this.numberOfDays,
    required this.onChanged,
  });

  @override
  State<StatefulWidget> createState() {
    return _DaysSelectionSliderState();
  }
}

class _DaysSelectionSliderState extends State<DaysSelectionSlider> {
  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final days = widget.numberOfDays.round();
    return Padding(
      padding: const EdgeInsets.fromLTRB(18, 12, 18, 12),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  'History range',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                ),
              ),
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: colors.primaryContainer,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  '$days day${days == 1 ? '' : 's'}',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: colors.onPrimaryContainer,
                  ),
                ),
              ),
            ],
          ),
          SliderTheme(
            data: SliderTheme.of(context).copyWith(
              trackHeight: 4,
              thumbShape: const RoundSliderThumbShape(enabledThumbRadius: 7),
            ),
            child: Slider(
              value: widget.numberOfDays,
              min: 1,
              max: 7,
              label: '$days',
              divisions: 6,
              onChanged: widget.onChanged,
            ),
          ),
        ],
      ),
    );
  }
}
