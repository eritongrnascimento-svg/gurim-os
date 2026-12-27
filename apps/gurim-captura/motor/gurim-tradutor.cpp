// gurim-tradutor: motor de tradução da Gurim Captura. Lê pedidos na entrada e responde na saída, sem rede.
// Pedido:   "<modelos> <bytes>\n", um caminho de config.yml por linha, e o texto.
// Resposta: "OK <bytes>\n" e o texto, ou "ERRO <bytes>\n" e a mensagem.
#include <future>
#include <iostream>
#include <map>
#include <string>
#include <vector>

#include "translator/parser.h"
#include "translator/response.h"
#include "translator/response_options.h"
#include "translator/service.h"

using namespace marian::bergamot;

static void responder(const char *estado, const std::string &t) {
  std::cout << estado << ' ' << t.size() << '\n' << t << std::flush;
}

int main() {
  std::ios::sync_with_stdio(false);
  AsyncService::Config cfg;
  cfg.numWorkers = 1;  // cada um guarda uma cópia do modelo na memória
  cfg.logger.level = "off";
  AsyncService servico(cfg);
  std::map<std::string, std::shared_ptr<TranslationModel>> modelos;
  responder("OK", "pronto");
  std::string linha;
  while (std::getline(std::cin, linha)) {
    size_t n = 0, bytes = 0;
    if (sscanf(linha.c_str(), "%zu %zu", &n, &bytes) != 2 || n < 1 || n > 2 || bytes > (1u << 20)) {
      responder("ERRO", "Pedido inválido.");
      return 1;
    }
    std::vector<std::string> caminhos(n);
    for (auto &c : caminhos) std::getline(std::cin, c);
    std::string texto(bytes, '\0');
    if (!std::cin.read(&texto[0], bytes)) return 1;
    try {
      std::vector<std::shared_ptr<TranslationModel>> usar;
      for (auto &c : caminhos) {
        auto &m = modelos[c];
        if (!m) m = servico.createCompatibleModel(parseOptionsFromFilePath(c));
        usar.push_back(m);
      }
      std::promise<Response> promessa;
      auto futuro = promessa.get_future();
      auto pronto = [&promessa](Response &&r) { promessa.set_value(std::move(r)); };
      if (n == 1)
        servico.translate(usar[0], std::move(texto), pronto, ResponseOptions());
      else
        servico.pivot(usar[0], usar[1], std::move(texto), pronto, ResponseOptions());
      responder("OK", futuro.get().target.text);
    } catch (const std::exception &e) {
      responder("ERRO", e.what());
    }
  }
  return 0;
}
