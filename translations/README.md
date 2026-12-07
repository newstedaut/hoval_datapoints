# translations.csv

Names + descriptions per `(fg, fn, dp)` key, generated from Hoval's own DE/EN text
columns via `tools/generate_translations.py`. Not committed here (would mean
re-hosting Hoval's copyrighted text) -- generate your own from the current xlsx:

```bash
python3 tools/generate_datapoints.py your-copy.xlsx        # -> datapoints.csv
python3 tools/generate_translations.py your-copy.xlsx datapoints.csv
```

Columns: `fg, fn, dp, name_de, desc_de, name_en, desc_en`.

Hoval maintains the English column patchily -- where `desc_en`/`name_en` is empty,
fall back to the German column.

## Community translations (committed)

Unlike `translations.csv`, the files below are our own work and ARE committed:

- **`translations/status_word_labels.csv`** — per-value labels for the numeric
  status datapoints listed in `community_additions/*/status_word_labels.csv`
  and `community_additions/HV/ventilation_status_labels.csv` (heating-circuit /
  DHW / heat-pump / smart-grid / UKA / ventilation status words, which Hoval
  types as plain `U8`). Columns:
  `fg, fn, dp, value, label_de, label_en, label_fr, label_it, source`.
  German master map ported from the
  [HoxPi](https://github.com/newstedaut/HoxPi) project (MIT) via `esp_canbus`'
  `generate_presets.py`; English mirrors it; **fr/it are new community
  translations, unverified — corrections welcome.** The HomeVent Italiano
  values 7+8 of `50-0-39652` are copied from workbook row 22704 (missing on
  row 22795).
  Heating-circuit values 5+6 and DHW values 3+4 come from the official Hoval
  datapoint list.
  So do heating-circuit values 15-19 and DHW value 7, which have not been observed
  on a unit.
  For `50-0-39652` this file intentionally carries only values 7 and 8: take the
  full set 0-8 from the workbook's `Text 0`-`Text 8` columns.
  Exception: the `60-254-34` rows come from our own measurements
  (`community_additions/WEZ/heat_generator_status_codes.csv`), not from HoxPi.
