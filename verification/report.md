# ACV-METHOD 2.0 — отчёт проверки

- метод: `ACV-METHOD 2.0`
- сгенерирован: 2026-12-10T06:15:57.661715+00:00
- итог: **exit 1** — refuted claim(s)
- K7: вход 9 / выход 9 (целостность: True)

## c01_confirmed
- claim: Retry.do повторяет вызов fn при ValueError до трёх раз
- claim_type: fact · proposed (LLM): confirmed → **verification_status (orchestrator): confirmed**
- check_result: passed · method: static_read
- policy_flags: [] · publication_allowed: True
  - evidence e1: U1 direct=True «for _ in range(self.attempts):» @ acme/api@1db61386dd73ac190204cafcc35d525848296160:src/retry.py:10-16 — anchor: ok
  - unknown: поведение при других типах исключений — в коде обрабатывается только ValueError

## c02_refuted
- claim: fixture c02_refuted
- claim_type: fact · proposed (LLM): refuted → **verification_status (orchestrator): refuted**
- check_result: passed · method: static_read
- policy_flags: [] · publication_allowed: True
  - evidence e1: U1 direct=True «TIMEOUT_SECONDS = 30» @ acme/api@1db61386dd73ac190204cafcc35d525848296160:src/config.py:1-1 — anchor: ok
  - unknown: контекст использования константы — нет данных о месте чтения

## c03_unconfirmed
- claim: fixture c03_unconfirmed
- claim_type: fact · proposed (LLM): unconfirmed → **verification_status (orchestrator): unconfirmed**
- check_result: not_run · method: static_read
- policy_flags: [] · publication_allowed: True
  - unknown: наличие теста на retry — тесты не подключены к прогону

## c04_recommendation
- claim: fixture c04_recommendation
- claim_type: recommendation · proposed (LLM): unconfirmed → **verification_status (orchestrator): unconfirmed**
- check_result: not_applicable · method: static_read
- policy_flags: [] · publication_allowed: True
  - unknown: нагрузочные характеристики — рекомендация не проверяема машиной

## c05_hypothesis
- claim: fixture c05_hypothesis
- claim_type: hypothesis · proposed (LLM): unconfirmed → **verification_status (orchestrator): unconfirmed**
- check_result: not_applicable · method: static_read
- policy_flags: [] · publication_allowed: True
  - evidence e1: U3 direct=False «for _ in range(self.attempts):» @ https://example.com/post — anchor: pending offline mode: external source not fetched
  - unknown: воспроизведение гипотезы — нет экспериментальной установки

## c06_remediation
- claim: fixture c06_remediation
- claim_type: assessment · proposed (LLM): unconfirmed → **verification_status (orchestrator): unconfirmed**
- check_result: passed · method: static_read
- policy_flags: [] · publication_allowed: True
  - evidence e1: U1 direct=True «for _ in range(self.attempts):» @ acme/api@1db61386dd73ac190204cafcc35d525848296160:src/retry.py:10-16 — anchor: ok
  - unknown: репрезентативность выборки — один модуль

## c07_b7
- claim: fixture c07_b7
- claim_type: recommendation · proposed (LLM): unconfirmed → **verification_status (orchestrator): unconfirmed**
- check_result: not_applicable · method: static_read
- policy_flags: [] · publication_allowed: True
  - unknown: применимость к конкретному пациенту — требуется специалист

## c08_stale
- claim: fixture c08_stale
- claim_type: fact · proposed (LLM): unconfirmed → **verification_status (orchestrator): unconfirmed**
- check_result: not_run · method: static_read
- policy_flags: [] · publication_allowed: True
  - evidence e1: U1 direct=True «last = None» @ acme/api@4b3d216e84b85beb97d097400122b3df5813d9cf:src/retry.py:13-19 — anchor: stale line_hash mismatch: semantics may have changed
  - unknown: сохранилась ли семантика после изменения файла — якорь пересчитывается оркестратором
  - unknown: якорь изменился — line_hash mismatch: semantics may have changed

## c09_anchor_history
- claim: fixture c09_anchor_history
- claim_type: fact · proposed (LLM): unconfirmed → **verification_status (orchestrator): unconfirmed**
- check_result: passed · method: static_read
- policy_flags: [] · publication_allowed: True
  - evidence e1: U1 direct=True «for _ in range(self.attempts):» @ acme/api@4b3d216e84b85beb97d097400122b3df5813d9cf:src/retry.py:13-19 — anchor: stale line_hash mismatch: semantics may have changed
    - anchor_history: 1db61386dd73 → 4b3d216e84b8 (rebase)
  - unknown: поведение при таймауте — не покрыто кодом
  - unknown: якорь изменился — line_hash mismatch: semantics may have changed
