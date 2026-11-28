# DR-880 MIDI Collection

Gera **patterns de bateria + baixo** para a **Boss DR-880** a partir de transcrições em Guitar Pro ou MIDI. Cada parte da música (intro, verso, refrão…) vira um pattern, e as partes são encadeadas no modo SONG da DR-880.

Guia completo em português: [GUIA_COMPLETO.md](GUIA_COMPLETO.md)

## Como funciona

```
Guitar Pro (.gp3/.gp4/.gp5)  ─┐
Guitar Pro (.gpx/.gp)  ─ MuseScore ─┤
MIDI (.mid)  ─────────────────┘
        │
        ▼
   dr880.py build
   - escolhe as faixas de bateria e de baixo
   - expande repetições e casas 1/2
   - força um único tempo (exigência da DR-880)
   - divide pelas seções e junta as partes idênticas
        │
        ▼
output/<Musica>/01_intro.mid, 02_verso.mid, ...  +  PLANO_DR880.txt
```

## Instalação

```powershell
py -m pip install -r requirements.txt
# Só para .gpx/.gp (Guitar Pro 6/7/8):
winget install Musescore.Musescore
```

## Uso

```powershell
# 1. Veja as faixas, as seções e os avisos do arquivo
py dr880.py inspect sources\where-is-my-mind.gp5

# 2. Crie/ajuste songs\<musica>.yaml (veja songs\where-is-my-mind.yaml)

# 3. Gere os patterns
py dr880.py build songs\where-is-my-mind.yaml

# 4. Valide contra as restrições da DR-880
py dr880.py check output\completa\Pixies
```

### Vários arquivos de uma vez (FreeMIDI)

```powershell
# Uma música por linha ("Título – Artista"):
py fetch_freemidi.py songs\lista.txt
# Um artista por linha (baixa tudo o que o FreeMIDI tem dele):
py fetch_freemidi.py --artists songs\artistas.txt

# Gera o lote baixado (o script imprime o comando exato):
py dr880.py build $(cat output/LOTE.txt)
```

`build` aceita vários YAML (inclusive `songs\*.yaml`) e `--mode both|full|parts`:

| Saída | Conteúdo |
|---|---|
| `output\completa\<Banda>\<Musica>.mid` | A música inteira num único pattern. `output\completa\LISTA.txt` resume tempo, compassos e as faixas presentes |
| `output\partes\<Banda>\<Musica>\` | Um pattern por seção, mais o `PLANO_DR880.txt` com a ordem do SONG. Sem marcadores, divide em blocos de 8 compassos (`auto_section_measures`) |

## Restrições da DR-880 (manual, p. 135–137)

- SMF Format 0 ou 1
- Tempo e compasso **somente no início**, de 20 a 260 BPM
- Um arquivo por importação, e o pattern de destino é sobrescrito
- Só são lidos os canais definidos em *MIDI Ch. Drum* e *MIDI Ch. Bass*. Este projeto usa **10** para a bateria e **2** para o baixo.

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `dr880.py` | Conversor (`inspect`, `build`, `check`) |
| `fetch_freemidi.py` | Busca e baixa MIDIs do FreeMIDI e cria os YAML |
| `drum_map.yaml` | Ajustes de notas de bateria GM → DR-880 |
| `songs/*.yaml` | Configuração de cada música |
| `sources/` | Arquivos de origem (GP/MIDI). **Não vai para o Git** |
| `output/` | MIDIs gerados. **Não vai para o Git** |

Os arquivos de músicas são transcrições protegidas por direitos autorais, para uso pessoal, e por isso ficam fora do repositório.
