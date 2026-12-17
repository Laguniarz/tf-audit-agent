# Nagranie GIF-a do README przez VHS (https://github.com/charmbracelet/vhs).
# Instalacja na Fedorze:  sudo dnf install vhs   (albo: go install github.com/charmbracelet/vhs@latest)
# Uruchom z katalogu tf-audit-agent:  vhs demo/demo.tape   ->  demo/demo.gif
Output demo/demo.gif
Set Shell "bash"
Set FontSize 15
Set Width 1300
Set Height 760
Set Theme "Catppuccin Mocha"
Set TypingSpeed 40ms
Env TFAUDIT_DEMO_DELAY "0.25"

Hide
Type "source .venv/bin/activate && clear" Enter
Show

Type "# Audyt infrastruktury AWS: bezpieczeństwo + koszty, poprawki sprawdzone narzędziami" Enter
Sleep 1s
Type "tfaudit ../demo-infra --demo --report raport.html" Enter
Wait+Screen@180s /Raport dla szefa/
Sleep 3s
Type "head -45 $(ls -d runs/*/ | tail -1)final.diff" Enter
Sleep 6s
