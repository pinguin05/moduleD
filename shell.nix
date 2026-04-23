{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
  name = "python-venv-env";

  # Пакеты, необходимые для работы
  buildInputs = with pkgs; [
    python3
    python3Packages.pip
    python3Packages.virtualenv
    
    # Системные зависимости для сборки некоторых python-пакетов (например, zlib, libxml2)
    stdenv.cc.cc.lib
    zlib
  ];

  # Переменные окружения для корректной работы линковок в Nix
  shellHook = ''
    # Создаем venv, если папки еще нет
    if [ ! -d ".venv" ]; then
      python -m venv .venv
    fi

    # Активируем виртуальное окружение
    source .venv/bin/activate

    # Устанавливаем переменные для корректного поиска динамических библиотек
    export LD_LIBRARY_PATH="${pkgs.stdenv.cc.cc.lib}/lib:$LD_LIBRARY_PATH"
    
    echo "Python venv activated!"
  '';
}
