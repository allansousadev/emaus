# Instalação do Emaús

> Este guia descreve os pacotes `.tar.gz` distribuídos à parte. Para instalar a partir do GitHub, siga a seção **Instalação local** do [README](README.md). O repositório não inclui os PDFs da NVI.

O Emaús é distribuído em dois pacotes, ambos com o código-fonte e os arquivos da Bíblia offline:

- `emaus-src-0.2.0.tar.gz`: sem executável; é compilado no computador de destino. Siga [Instalar a partir do código-fonte](#instalar-a-partir-do-código-fonte).
- `emaus-linux-x86_64.tar.gz`: com executável para Linux x86-64, compilado em Fedora Linux. Siga [Instalar o pacote com executável](#instalar-o-pacote-com-executável). Em sistemas com bibliotecas incompatíveis ou outra arquitetura, compile no computador de destino.

## Requisitos

- Linux com sessão gráfica GNOME, GTK 4.16+ e Libadwaita 1.6+. O instalador configura o atalho global usando as configurações do GNOME e agenda notificações com systemd de usuário.
- Python 3 do sistema, PyGObject e Pycairo.
- `pdftotext` e `pdftoppm` (Poppler), `zenity`, `gtk-launch`, `xdg-open`, `notify-send` e, em Wayland, `wl-copy` e `wl-paste`.
- Os arquivos `AT-NVI-Pt.pdf` e `NT-NVI-Pt.pdf` na pasta do aplicativo, incluídos neste pacote.

No Fedora, instale as dependências com:

```sh
sudo dnf install python3 python3-gobject python3-cairo gtk4 libadwaita gtk3 \
  poppler-utils zenity xdg-utils libnotify wl-clipboard
```

## Instalar a partir do código-fonte

1. Instale as ferramentas de compilação, além das dependências acima:

   ```sh
   sudo dnf install rust cargo gcc make glib2
   ```

2. Copie `emaus-src-0.2.0.tar.gz` para o computador de destino. Na pasta em que ele está, extraia-o no local definitivo do aplicativo:

   ```sh
   mkdir -p "$HOME/Aplicativos"
   tar -xzf emaus-src-0.2.0.tar.gz -C "$HOME/Aplicativos"
   cd "$HOME/Aplicativos/emaus"
   ```

3. Compile. O projeto não tem dependências externas do Cargo, portanto esta etapa não usa a internet:

   ```sh
   cargo build --release --locked --offline
   ```

4. Dentro de uma sessão GNOME do usuário, sem `sudo`, instale e prepare os versículos diários:

   ```sh
   /usr/bin/python3 install.py
   /usr/bin/python3 importar-pdfs.py
   ```

   A importação substitui `~/.local/share/emaus/biblia.tsv`, se já existir.

5. Verifique a instalação:

   ```sh
   ~/.local/bin/emaus --check
   ```

O instalador faz as mesmas alterações descritas na seção seguinte. Não mova a pasta após a instalação.

## Instalar o pacote com executável

1. Copie o arquivo `emaus-linux-x86_64.tar.gz` para o computador de destino e extraia-o. No terminal, por exemplo:

   ```sh
   mkdir -p "$HOME/Aplicativos"
   tar -xzf emaus-linux-x86_64.tar.gz -C "$HOME/Aplicativos"
   cd "$HOME/Aplicativos/emaus"
   ```

2. Mantenha a pasta extraída no local definitivo e, dentro de uma sessão GNOME do usuário, execute:

   ```sh
   /usr/bin/python3 install.py
   /usr/bin/python3 importar-pdfs.py
   ```

O instalador cria `~/.local/bin/emaus`, os atalhos do aplicativo e da Bíblia, configura `Ctrl+Espaço` e ativa a notificação diária às 10h30. Ele interrompe a instalação se o comando `emaus` já apontar para outro local ou se detectar conflito para esse atalho. Caso o IBus use `Ctrl+Espaço` para trocar o método de entrada, o instalador remove essa combinação dos gatilhos do IBus. A importação prepara 11 versículos de Gênesis para o versículo diário; a leitura offline usa os PDFs completos.

3. Abra **Emaús** no menu de aplicativos ou execute `~/.local/bin/emaus`. Pesquise `biblia` para abrir o leitor e `versiculo` para o versículo do dia.

Não mova a pasta após a instalação: o comando e o serviço agendado apontam para o executável dentro dela. Se desejar mudar o local, atualize os caminhos instalados antes de executá-lo novamente.

## Compilar no computador de destino

Se o executável fornecido não funcionar na distribuição ou arquitetura de destino, instale Rust e Cargo e execute, na pasta extraída:

```sh
cargo build --release
/usr/bin/python3 install.py
```

O executável gerado fica em `target/release/rudra-rs`. Mantenha essa estrutura junto aos PDFs e à pasta `assets`.

## Verificação e dados

```sh
~/.local/bin/emaus --search biblia
systemctl --user status emaus-versiculo.timer
```

O comando de busca produz campos separados por bytes NUL; sua saída pode não ser legível no terminal. A confirmação principal é abrir o aplicativo e pesquisar `biblia`. Se o atalho ou o timer não forem criados, confira se o instalador foi executado na sessão GNOME do usuário e se `Ctrl+Espaço` está livre.

Favoritos, trechos, progresso e tamanho da fonte ficam em `~/.local/share/emaus/leitura.json`; os versículos diários importados ficam em `~/.local/share/emaus/biblia.tsv`. Copie esses arquivos separadamente caso queira transferir seus dados. Os PDFs são da NVI de 2005. A extração para leitura por capítulos pode ter falhas; use **Páginas do PDF** para consultar o original.
