FROM elixir:1.17.3-otp-27@sha256:0dcd5012ce7449eef13e92ae5dcd67094bedd71857b825d9a6076e9f51633b81 AS build
WORKDIR /ortex
ENV MIX_ENV=test
RUN curl -fsSL https://sh.rustup.rs -o /tmp/rustup.sh && sh /tmp/rustup.sh -y --profile minimal --default-toolchain 1.88.0
ENV PATH="/root/.cargo/bin:${PATH}"
ADD https://github.com/HashNuke/ortex.git#feat/onnx-intra-op-threads /ortex/
# Only the CPU execution provider is needed for this comparison.
RUN echo 'config :ortex, Ortex.Native, features: []' >> config/config.exs && mix local.hex --force && mix local.rebar --force && mix deps.get --only test && mix compile
RUN curl -fLsS https://raw.githubusercontent.com/snakers4/silero-vad/5cd7945676eb32225748052e2e6a0580e4686a08/src/silero_vad/data/silero_vad.onnx -o /tmp/silero.onnx && echo '1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3  /tmp/silero.onnx' | sha256sum -c - && curl -fsSL https://raw.githubusercontent.com/snakers4/silero-vad/5cd7945676eb32225748052e2e6a0580e4686a08/LICENSE -o /tmp/SILERO-LICENSE
# Materialize ebin and priv (Mix uses symlinks); omit native build caches.
RUN mkdir -p /runtime && for app in _build/test/lib/*; do dst=/runtime/$(basename "$app"); mkdir "$dst"; cp -RL "$app/ebin" "$dst/"; if test -d "$app/priv"; then cp -RL "$app/priv" "$dst/"; fi; done
COPY quick-brown-fox.wav prepare_audio.py /audio/
RUN python3 /audio/prepare_audio.py /audio/quick-brown-fox.wav /tmp/input.pcm
FROM elixir:1.17.3-otp-27-slim@sha256:3ba74272df27642b7922b319a46b16d97addd55d0de0bbf96ec91324ebc2d787
WORKDIR /bench
COPY --from=build /runtime /bench/lib
COPY --from=build /tmp/silero.onnx /tmp/SILERO-LICENSE /tmp/input.pcm /bench/
COPY --from=build /ortex/LICENSE /bench/ORTEX-LICENSE
ENV ERL_LIBS=/bench/lib
COPY benchmark.exs /bench/
ENTRYPOINT ["elixir", "/bench/benchmark.exs"]
