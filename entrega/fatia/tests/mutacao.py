"""Teste de mutação: quebra o código em 14 lugares e confere que algum teste falha. Rode de entrega/fatia: python tests/mutacao.py"""
import subprocess, sys, pathlib, shutil
M = [
 ("girassol/crm.py","self.trevo.buscar_contato(telefone) or self.trevo.criar_contato(telefone)","self.trevo.criar_contato(telefone)","POST sem GET antes"),
 ("girassol/atendimento.py","limpa = limpar_entrada(texto)","limpa = limpar_entrada(texto); limpa.texto = texto","sem limpeza CPF/senha"),
 ("girassol/politica.py",'if "perda_gestacional" in sinais:','if False:',"sem rota de perda"),
 ("girassol/grafo.py",'if estado.get("modo") == "humano":','if False:',"Bia ignora a equipe"),
 ("girassol/grafo.py",'if not estado.get("violacoes"):','if True:',"sem validação de saída"),
 ("girassol/canal.py","if evento.id in self.vistos:","if False:","sem dedupe"),
 ("girassol/grafo.py","sinais |= politica.sinais_do_modelo(analise)","pass","ignora sinais do modelo"),
 ("girassol/guardas.py",'r"\\b(troc|troqu|mud|alter)"','r"\\btroc"',"regressão do bug 'troque'"),
 ("girassol/atendimento.py",'if self.estado(telefone).get("bloqueio_bia"):','if False:',"perda pode voltar p/ Bia"),
 ("girassol/atendimento.py","self.crm.esquecer(telefone)","pass","exclusão não limpa fila CRM"),
 ("girassol/atendimento.py","except Exception as e:  # bug nosso","except ZeroDivisionError as e:  # bug nosso","sem captura de erro do grafo"),
 ("girassol/canal.py","key=lambda e: e.ts","key=lambda e: 0","sem ordenar por horário"),
 ("girassol/politica.py","if d < limite_passado or meses_a_frente > 10:","if False:","sem validar data do modelo"),
 ("girassol/grafo.py",'if fecha < proximo_expediente(agora) else ""','if False else ""',"sem aviso da janela 24h"),
]
vivos=0
for f,a,b,nome in M:
    p=pathlib.Path(f); orig=p.read_text(); assert a in orig,(nome)
    p.write_text(orig.replace(a,b,1))
    r=subprocess.run([sys.executable,"-m","pytest","-q","-x"],capture_output=True,text=True)
    p.write_text(orig)
    morto = r.returncode!=0
    vivos += not morto
    falhou=[l.split("::")[1].split(" ")[0] for l in r.stdout.splitlines() if l.startswith("FAILED")]
    print(("MORTO " if morto else "VIVO  ")+f"{nome:32s} {falhou[:1]}")
print(f"{len(M)-vivos}/{len(M)} mutantes mortos")
