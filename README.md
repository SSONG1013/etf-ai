# etf-ai

QQQ, QLD, TQQQ, SPY, AIQ의 차트·전망·투자 환경을 AI(Claude)가 매일 분석해 기록하는 저장소입니다. 개인 학습용이며 투자 권유가 아닙니다. 해당 자료는 AI를 기반으로 만들었습니다. 참고자료만으로 활용하시길 바랍니다.

- `data/metrics.json`: GitHub Actions가 계산한 지표. 시세 원본은 싣지 않습니다.
- `analysis/`: 날짜별 AI 분석. 지난 분석은 고치지 않고 실제 결과로 채점합니다.
- `GUIDE.md`: AI가 지키는 분석 원칙

## 폰 화면
2026-12-17 최종본 1.0. 화면에는 QQQ, SPY, AIQ만 나오고 QLD, TQQQ는 계산과 기록만 한다. `app/` 파일을 고치면 `index.html`의 `?v=` 숫자를 올려야 폰에 바로 반영된다.

`index.html`과 `app/`은 휴대폰 홈 화면에 추가해 쓰는 보기 전용 앱이다(GitHub Pages). 이 저장소의 분석을 그대로 읽으며 가격, 키, 보유 수량은 다루지 않는다.
