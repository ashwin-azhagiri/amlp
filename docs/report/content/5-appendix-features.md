The model uses these 22 features for each site. The last column shows which
model first used each one: the baseline model with 8 features, the model with
19, or the final model with 22. Ages and time spans are
measured up to the date of the baseline snapshot.

| Group | Feature | What it is | Since |
| --- | --- | --- | ---: |
| Wells | Wells at the site | The number of wells the state lists for the site | 19 |
| | Wells still to be plugged | How many of them the state lists as not yet plugged | 8 |
| | Wells matched to the site | Wells in the state's wells file that we matched to the site | 8 |
| | Age of the oldest well | Years since drilling of the site's oldest well began | 8 |
| | Median well age | Median age of the wells, in years | 19 |
| | Median measured depth | Median length of the wells along the bore, in feet | 8 |
| | Maximum measured depth | The length of the site's longest well, in feet | 19 |
| | Median vertical depth | Median depth of the wells straight down, in feet | 8 |
| | Share of wells plugged | The fraction of the site's wells that are plugged | 19 |
| | Share of wells shut in | The fraction that are closed but not plugged | 19 |
| | Share of wells producing | The fraction that are producing | 19 |
| | Time since the last status change | Median days since a well's status last changed | 19 |
| | Median ground elevation | Median ground elevation of the wells, in feet | 19 |
| | Most common well class | The class that most of the site's wells belong to | 8 |
| Inspections | Days since the last inspection | Days since the site was last inspected | 8 |
| | Recent inspections | Inspections in the last three years | 8 |
| | Recent corrective actions | Inspections in the last three years with a corrective action | 19 |
| | Spill records | Inspections, in any year, that recorded a spill | 19 |
| Location | Basin | The oil and gas basin the site is in | 19 |
| | Distance to the nearest town | Kilometers to the nearest Census place with residents | 22 |
| | Distance to the nearest larger town | Kilometers to the nearest Census place of 10,000 or more | 22 |
| | Surface ownership | Who owns the land surface, as the state records it | 22 |

: {tbl-colwidths="[12,29,51,8]"}
