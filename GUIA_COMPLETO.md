# Guia completo: clássicos do rock na Boss DR-880

## 1. Onde conseguir as músicas

Em ordem de preferência:

1. **Guitar Pro** (`.gp5`, `.gpx`, `.gp`): bateria e baixo transcritos nota por nota, já na grade, muitas vezes com marcadores de seção (Intro/Verse/Chorus). Fontes: Songsterr (assinatura Plus), Ultimate Guitar ("Official"/Pro) e sites de arquivos GP gratuitos.
2. **MIDI pronto** (FreeMIDI, BitMIDI etc.): fácil de achar, mas a qualidade varia muito. Use `quantize: 16` no YAML.
3. **Clone Hero / Rock Band:** ótimo para bateria, mas o baixo não tem notas reais. Ainda não é suportado.

Salve os arquivos em `sources/`.

## 2. Gerar os patterns

```powershell
py dr880.py inspect sources\musica.gp5
```

Confira:
- se as faixas **BATERIA** e **BAIXO** foram identificadas. Se não, use `drum_track` e `bass_track` no YAML;
- as **seções**. Se não houver, defina `sections` no YAML por número de compasso;
- os **avisos** de mudança de tempo ou de compasso.

Copie `songs\where-is-my-mind.yaml`, ajuste o arquivo e rode:

```powershell
py dr880.py build songs\musica.yaml
py dr880.py check output\completa\<Banda>
```

Antes de levar para a DR-880, ouça os `.mid` no PC (MuseScore ou Windows Media Player).

O arquivo `output\partes\<Banda>\<Musica>\PLANO_DR880.txt` mostra:
- qual arquivo vai em qual pattern (a partir do U401, por padrão);
- a ordem para montar o SONG;
- o tempo.

## 3. Importar na DR-880 (manual, p. 134–136)

**Uma vez só: modo STORAGE**
1. Com a DR-880 parada, aperte **[EDIT]**, vá até **USB** e aperte **[ENTER]**.
2. Vá até **MODE**, aperte **[ENTER]**, gire o dial **VALUE** até **STORAGE** e aperte **[EXIT]**.
3. **Desligue e ligue a DR-880.** Se aparecer "Check USB Mode!", esse passo não foi feito.

**Para cada arquivo:**
1. Conecte o cabo USB.
2. Aperte **[EDIT]**, vá até **USB** e aperte **[ENTER]**. Depois vá até **IMPORT** e aperte **[ENTER]**.
3. Configure:
   - **MIDI Ch. Drum = 10**
   - **MIDI Ch. Bass = 2**
   - **PATTERN** = o número do `PLANO_DR880.txt`. **Esse pattern será sobrescrito.**
4. O display mostra "1. Copy one SMF. 2. Close Connection." **Arraste um único `.mid`** para o disco **BOSS_DR-880**.
5. **Ejete o disco no PC**: clique com o botão direito em BOSS_DR-880 e escolha **Ejetar**.
6. **Aperte [EXIT] na DR-880.** Sem isso, nada acontece. Aparece "Now writing…" e o pattern é importado.
7. Repita a partir do passo 2 para o próximo arquivo.

## 4. Montar o SONG

No modo SONG da DR-880, crie uma música nova e insira os patterns na ordem do `PLANO_DR880.txt`. Por exemplo, "U402 Verso ×2" significa inserir o U402 duas vezes ou colocar 2 repetições. Ajuste o tempo do song para o valor indicado.

## 5. Primeiro teste: ajustes finos

Importe primeiro **uma parte só** (o verso) e verifique:

| Problema | Solução |
|---|---|
| Um instrumento da bateria soa errado | Adicione o mapeamento em `drum_map.yaml` |
| Baixo grave ou agudo demais | `bass_transpose: 12` ou `-12`, ou ajuste `bass_range` |
| Notas "tortas", fora do tempo | `quantize: 16` (ou `8`) |
| Loop com buraco ou atravessado | Confira as `sections` (números de compasso) |
| Erro na importação | Rode `py dr880.py check` e veja o motivo |
