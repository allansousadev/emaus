# Emaús

Lançador de aplicativos GTK 4/Libadwaita com backend Rust. O nome remete ao encontro de Jesus com os discípulos no caminho de Emaús, em Lucas 24:13–35. Digite `emaus` para abrir a passagem na NVI pelo navegador padrão.

## Instalação local

Requer Linux com sessão GNOME (Wayland ou X11), systemd de usuário, Rust/Cargo e Python 3 do sistema com PyGObject, GTK 4.16+ e Libadwaita 1.6+. Também usa `zenity`, `gtk-launch`, `xdg-open`, `notify-send`, `pdftotext`/`pdftoppm` (Poppler) e, no Wayland, `wl-copy`/`wl-paste`.

### Com comandos

1. Dependências (Fedora):

   ```sh
   sudo dnf install git rust cargo gcc make python3 python3-gobject python3-cairo \
     gtk4 libadwaita gtk3 glib2 poppler-utils zenity xdg-utils libnotify wl-clipboard
   ```

   Debian/Ubuntu: `sudo apt install git cargo build-essential python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1 poppler-utils zenity xdg-utils libnotify-bin wl-clipboard`.

2. Clone no local definitivo (o comando `emaus` e o timer apontam para esta pasta; não a mova depois):

   ```sh
   mkdir -p "$HOME/Aplicativos"
   git clone https://github.com/allansousadev/emaus.git "$HOME/Aplicativos/emaus"
   cd "$HOME/Aplicativos/emaus"
   ```

3. Compile, teste e instale, dentro da sessão gráfica do usuário e sem `sudo`:

   ```sh
   cargo build --release --locked
   make test            # opcional: exige mutter e dbus-run-session
   /usr/bin/python3 install.py
   ~/.local/bin/emaus --check
   ```

4. Bíblia (opcional). O texto da NVI tem direitos autorais e **não** faz parte do repositório. Se você possui os PDFs, copie `AT-NVI-Pt.pdf` e `NT-NVI-Pt.pdf` para a raiz do projeto e rode `/usr/bin/python3 importar-pdfs.py`. Outra opção é importar uma Bíblia JSON de fonte licenciada: `/usr/bin/python3 importar-biblia.py /caminho/biblia.json` (formato em [Bíblia offline](#bíblia-offline)).

`install.py` cria `~/.local/bin/emaus`, os atalhos `.desktop`, o atalho global `Ctrl+Espaço` no GNOME e ativa o timer `emaus-versiculo.timer` (versículo diário às 10:30; clicar na notificação abre a Bíblia no capítulo do versículo). Atalhos existentes são preservados. Para desinstalar: `systemctl --user disable --now emaus-versiculo.timer` e remova `~/.local/bin/emaus`, `~/.local/share/applications/io.github.emaus.*.desktop` e o atalho em Configurações > Teclado.

### Com um agente de IA

Abra um terminal e peça ao agente de sua preferência para fazer a instalação. Ele executa os passos acima e pede confirmação antes de usar `sudo`.

```sh
# Claude Code
claude "Clone https://github.com/allansousadev/emaus em ~/Aplicativos/emaus e instale seguindo o README.md: dependências, cargo build --release --locked, make test, /usr/bin/python3 install.py e emaus --check. Peça confirmação antes de usar sudo."

# OpenAI Codex CLI
codex "Clone https://github.com/allansousadev/emaus em ~/Aplicativos/emaus e instale seguindo o README.md. Peça confirmação antes de usar sudo."

# Google Gemini CLI
gemini -i "Clone https://github.com/allansousadev/emaus em ~/Aplicativos/emaus e instale seguindo o README.md. Peça confirmação antes de usar sudo."
```

Qualquer outro agente com acesso ao terminal (Cursor, Aider, Copilot CLI etc.) serve: basta pedir que siga a seção [Com comandos](#com-comandos). Revise os comandos que o agente propõe antes de aprová-los.

## Uso

- `!:` ou `help:`: lista comandos; digite texto após o prefixo para filtrar. Selecione um comando para preenchê-lo.

- Texto: busca aplicativos registrados, incluindo exportações Flatpak, arquivos AppImage não ocultos na pasta pessoal e arquivos pelo nome, na pasta pessoal e no sistema; também oferece busca Google e YouTube no navegador padrão.
- `app: nome`: busca somente aplicativos; `app:` lista aplicativos registrados e AppImages na pasta pessoal.
- `arq: nome`: busca somente arquivos; `dir: nome`: busca somente diretórios. Busca por nome, sem diferenciar maiúsculas e minúsculas, na pasta pessoal não oculta e em `/opt`, `/usr`, `/etc` e `/srv`, até 200 resultados.
- `web: texto`, `yt: texto`, `ddg: texto`, `wiki: texto`: busca no Google, YouTube, DuckDuckGo ou Wikipédia. Prefixos aceitam maiúsculas e minúsculas.
- `sis:`: bloquear, suspender, encerrar sessão, reiniciar ou desligar. As três últimas pedem confirmação do GNOME. Também aparecem na busca normal a partir de 4 letras.
- `2+3*4` ou `= conta`: calcula; selecionar copia o resultado. Aceita `+ - * / ^ % ( )`; vírgula e ponto são separadores decimais.
- `config`: preferências. `limpar historico`: esquece os aplicativos mais usados.
- `cmd: comando`: executa comando no shell.
- `. texto`: busca arquivos e pastas não ocultos na pasta pessoal e no sistema, até 200 resultados.
- `g`, `yt`, `ddg`, `w` seguidos de texto: busca específica na web.
- `emaus`: passagem bíblica de Lucas 24:13–35.
- `aleatorio` ou `versiculo: aleatorio`: sorteia um versículo da Bíblia importada.
- `versiculo`: mostra o mesmo versículo selecionado para o dia e abre a leitura ao selecionar.
- `> comando`: executa comando no shell; `cb` edita o clipboard Wayland.

AppImages precisam estar executáveis. A busca não diferencia acentos. Aplicativos aparecem imediatamente; os arquivos chegam depois, à medida que a pesquisa percorre nomes (não conteúdo) na pasta pessoal e no sistema. Selecionar um binário do sistema abre a pasta que o contém. Aplicativos sem arquivo `.desktop` nem AppImage não são detectados automaticamente.

## Filtros e atalhos

Os botões abaixo da busca aplicam os prefixos (`app:`, `arq:` etc.) ao texto digitado.

| Atalho | Ação |
| --- | --- |
| `Alt+1` a `Alt+9` | Abrir o resultado correspondente |
| `Ctrl+Enter` | Mostrar o arquivo na pasta |
| `Ctrl+Shift+C` | Copiar o caminho do arquivo |
| `Ctrl+,` | Preferências |
| `Ctrl +`, `Ctrl −`, `Ctrl 0` | Aumentar, diminuir ou restaurar a fonte |
| `Esc` | Fechar |

## Preferências

Tema, tamanho da fonte, espaçamento, tamanho da janela, animações, atalhos visíveis, arquivos do sistema e histórico. O tema padrão segue o GNOME (claro/escuro e cor de destaque); o tema também vale para o leitor da Bíblia, que mantém seu próprio tamanho de fonte. Os dados ficam em `~/.config/emaus/config.ini` e o histórico em `~/.local/share/emaus/historico.tsv`.

## Testes e diagnóstico

```sh
make test    # formatação, testes Rust, integridade e interface
make check   # ou emaus --check: verifica dependências e instalação
```

Os testes de interface usam um GNOME invisível (`mutter` e `dbus-run-session`), com pasta pessoal temporária. Os de integridade substituem programas externos por simulações.

Os PDFs da NVI não são versionados: copie-os para a raiz do projeto.

## Bíblia offline

Digite `biblia` para ler os dois PDFs locais de NVI (`AT-NVI-Pt.pdf` e `NT-NVI-Pt.pdf`). Use os botões para favoritar e marcar páginas como lidas. Navegue por livro e capítulo, use A− e A+ para ajustar a fonte e selecione um trecho para usar **Salvar seleção**. A extração automática pode apresentar falhas em algumas páginas; **Páginas do PDF** abre o documento original e os favoritos anteriores; **Favoritos e salvos** permite reabrir páginas e remover itens. O progresso e os trechos ficam em `~/.local/share/emaus/leitura.json`.

Os PDFs fornecidos datam de 2005 e não são a revisão NVI mais recente. A leitura abrange os dois PDFs completos; a seleção automática para `versiculo` e notificações contém 11 versículos conferidos de Gênesis extraídos desses PDFs, não a Bíblia inteira. Para preparar essa seleção:

```sh
python3 importar-pdfs.py
```

É possível importar uma Bíblia JSON completa de fonte licenciada com `python3 importar-biblia.py /caminho/biblia.json`. O JSON deve ter `books`, cada livro com `name` e `chapters`; cada capítulo com `chapter` e `verses`; cada versículo com `verse`, `text` e opcionalmente `name`. Ambas as importações substituem `~/.local/share/emaus/biblia.tsv`. O versículo do dia depende da data local.

Para verificar o agendamento: `systemctl --user status emaus-versiculo.timer`. Para desativar: `systemctl --user disable --now emaus-versiculo.timer`.
