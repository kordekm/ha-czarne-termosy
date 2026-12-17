# czarneTermosy

Integracja Home Assistant z serwisem [Czarne Termosy](https://termosy.dziub.io). Pokazuje, co każde z Twoich dzieci je w poszczególne dni bieżącego tygodnia.

Projekt nieoficjalny, niezwiązany z operatorem serwisu. Integracja tylko odczytuje dane: niczego nie zamawia, nie anuluje i nie korzysta z portfela.

## Instalacja

Wymaga Home Assistant 2026.10 lub nowszego.

1. Otwórz Marketplace (dawniej HACS) i dodaj adres tego repozytorium jako własne, kategoria **Integration**.
2. Zainstaluj **czarneTermosy** i uruchom ponownie Home Assistanta.
3. Ustawienia → Urządzenia i usługi → Dodaj integrację → **czarneTermosy**.
4. Podaj e-mail i hasło konta rodzica.

Drugie konto rodzica dodasz tak samo, jako kolejny wpis.

## Encje

Każde dziecko z cateringiem to osobne urządzenie z siedmioma sensorami: **Dziś**, **Jutro** oraz **Poniedziałek**–**Piątek**. Nowe dziecko pojawia się samo przy najbliższym odświeżeniu.

| Stan | Znaczenie |
|---|---|
| `Obiad: Zupa pomidorowa, Naleśniki` | posiłek zamówiony |
| `Obiad: zamówiony, brak jadłospisu` | zamówiony, ale menu nie jest jeszcze opublikowane |
| `Brak zamówienia` | szkoła ma posiłki, dziecko nie ma zamówienia |
| `Brak posiłków` | weekend lub dzień wolny |

Jeśli szkoła ma danego dnia kilka dań głównych, stan zawiera wszystkie, bo serwis nie podaje, które dostanie dziecko.

Atrybuty: `data`, `status` (`zamówione`, `brak zamówienia`, `brak posiłków`), `posilki` (zamówione) i `jadlospis` (pełne menu z alergenami).

Dane odświeżają się co 3 godziny i tuż po północy.

## Karta tygodnia

Karta Markdown, która sama obejmuje wszystkie dzieci:

```yaml
type: markdown
title: Posiłki w tym tygodniu
content: |
  {%- set ns = namespace(kids=[]) -%}
  {%- for e in integration_entities('czarne_termosy') -%}
  {%- set d = device_id(e) -%}
  {%- set ns.kids = ns.kids + [{'id': d, 'name': device_attr(d, 'name_by_user') or device_attr(d, 'name')}] -%}
  {%- endfor -%}
  {%- set kids = ns.kids | unique(attribute='id') | sort(attribute='name') -%}
  {%- set today = now().date() -%}
  {%- set monday = today - timedelta(days=today.weekday()) -%}
  | Dzień |{% for k in kids %} {{ k.name }} |{% endfor %}
  |:--|{% for k in kids %}:--|{% endfor %}
  {% for label in ['Poniedziałek', 'Wtorek', 'Środa', 'Czwartek', 'Piątek'] -%}
  {%- set day = monday + timedelta(days=loop.index0) -%}
  {%- set b = '**' if day == today else '' -%}
  | {{ b }}{{ label }}{{ b }} |{% for k in kids -%}
  {%- set e = device_entities(k.id) | select('is_state_attr', 'data', day.isoformat()) | first | default('') %} {{ b }}{{ states(e) if e else 'brak danych' }}{{ b }} |{% endfor %}
  {% endfor %}
```

## Licencja

[MIT](LICENSE)
