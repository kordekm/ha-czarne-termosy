# Czarne Termosy

Integracja Home Assistant z serwisem [Czarne Termosy](https://termosy.dziub.io). Pokazuje, co każde z Twoich dzieci je w poszczególne dni bieżącego tygodnia.

Projekt nieoficjalny, niezwiązany z operatorem serwisu. Integracja tylko odczytuje dane: niczego nie zamawia, nie anuluje i nie korzysta z portfela.

## Instalacja

Wymaga Home Assistant 2026.10 lub nowszego.

1. Otwórz Marketplace (dawniej HACS) i dodaj adres tego repozytorium jako własne, kategoria **Integration**.
2. Zainstaluj **Czarne Termosy** i uruchom ponownie Home Assistanta.
3. Ustawienia → Urządzenia i usługi → Dodaj integrację → **Czarne Termosy**.
4. Podaj e-mail i hasło konta rodzica.

Drugie konto rodzica dodasz tak samo, jako kolejny wpis.

## Encje

Każde dziecko z cateringiem to osobne urządzenie z siedmioma sensorami: **Dziś**, **Jutro** oraz **Poniedziałek**–**Piątek**. Nowe dziecko pojawia się samo przy najbliższym odświeżeniu.

| Stan | Znaczenie |
|---|---|
| `Obiad zamówiony` | posiłek zamówiony, dania są w atrybutach |
| `Zamówione: śniadanie, obiad` | zamówiony więcej niż jeden posiłek |
| `Obiad zamówiony, brak jadłospisu` | zamówiony, ale menu nie jest jeszcze opublikowane |
| `Brak zamówienia` | szkoła ma posiłki, dziecko nie ma zamówienia |
| `Brak posiłków` | weekend lub dzień wolny |

Jeśli szkoła ma danego dnia kilka dań głównych, atrybuty zawierają wszystkie, bo serwis nie podaje, które dostanie dziecko.

Atrybuty: `data`, `status` (`zamówione`, `brak zamówienia`, `brak posiłków`), `opis` (pełny tekst, np. do komunikatu głosowego), `posilki` (zamówione) i `jadlospis` (pełne menu z alergenami).

Dane odświeżają się co 3 godziny i tuż po północy.

## Karta tygodnia

Karta Markdown z menu na dziś i jutro oraz podglądem tygodnia. Sama obejmuje wszystkie dzieci i łączy te, które mają to samo menu. Dania wegetariańskie są pisane kursywą.

```yaml
type: markdown
title: Posiłki dzieci
content: |
  {%- set days = ['poniedziałek', 'wtorek', 'środa', 'czwartek', 'piątek', 'sobota', 'niedziela'] -%}
  {%- macro find(dev, day) -%}
  {{ device_entities(dev) | select('is_state_attr', 'data', day.isoformat()) | first | default('') }}
  {%- endmacro -%}
  {%- macro meals(dev, day) -%}
  {%- set e = find(dev, day) -%}
  {%- if not e -%}Brak danych
  {%- elif state_attr(e, 'status') != 'zamówione' -%}{{ state_attr(e, 'status') | capitalize }}
  {%- else -%}
  {%- set served = state_attr(e, 'posilki') -%}
  {%- for p in served -%}
  {%- if served | count > 1 or p.posilek != 'Obiad' -%}{{ '\n\n' }}{{ p.posilek }}:{{ '\n' }}{%- endif -%}
  {%- for dish in p.dania -%}
  {%- set d = dish | regex_replace('^[/ ]+', '') -%}
  {%- set d = d[:1] | upper ~ d[1:] -%}
  {%- set i = '_' if d | lower | regex_search('^wege|wegań|wegetar') else '' -%}
  {{ '\n- ' ~ i ~ d ~ i }}
  {%- else -%}{{ '\n- zamówione, brak jadłospisu' }}
  {%- endfor -%}
  {%- endfor -%}
  {%- endif -%}
  {%- endmacro -%}
  {%- set ns = namespace(kids=[], groups=[]) -%}
  {%- for e in integration_entities('czarne_termosy') -%}
  {%- set d = device_id(e) -%}
  {%- set name = device_attr(d, 'name_by_user') or device_attr(d, 'name') -%}
  {%- set ns.kids = ns.kids + [{'id': d, 'name': name.split(' ')[0]}] -%}
  {%- endfor -%}
  {%- set kids = ns.kids | unique(attribute='id') | sort(attribute='name') -%}
  {%- set today = now().date() -%}
  {%- for label, day in [('Dziś', today), ('Jutro', today + timedelta(days=1))] -%}
  {{ '### ' ~ label ~ ', ' ~ days[day.weekday()] ~ '\n\n' }}
  {%- set ns.groups = [] -%}
  {%- for k in kids -%}
  {%- set ns.groups = ns.groups + [{'name': k.name, 'text': meals(k.id, day)}] -%}
  {%- endfor -%}
  {%- for text, group in ns.groups | groupby('text') -%}
  {{ '**' ~ group | map(attribute='name') | join(', ') ~ '**' }}
  {{- text if text.startswith('\n') else ': ' ~ text }}{{ '\n\n' }}
  {%- endfor -%}
  {%- endfor -%}
  {{ '### Ten tydzień\n\n| | Pn | Wt | Śr | Cz | Pt |\n|:--|:-:|:-:|:-:|:-:|:-:|\n' }}
  {%- for k in kids -%}
  {{ '| ' ~ k.name ~ ' |' }}
  {%- for i in range(5) -%}
  {%- set e = find(k.id, today + timedelta(days=i - today.weekday())) -%}
  {{ ' ' ~ ('✅' if e and is_state_attr(e, 'status', 'zamówione') else '–' if e else '?') ~ ' |' }}
  {%- endfor -%}
  {{ '\n' }}
  {%- endfor -%}
```

## Licencja

[MIT](LICENSE)
