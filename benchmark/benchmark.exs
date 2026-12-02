defmodule SileroBenchmark do
  @streams 25
  @period_us 32_000

  def run(mode) do
    {:ok, _} = Application.ensure_all_started(:ortex)
    before = threads()

    model =
      case mode do
        "auto" -> Ortex.load("silero.onnx", [:cpu], 3)
        "one" -> Ortex.load("silero.onnx", [:cpu], 3, 1)
      end

    new_threads = MapSet.size(MapSet.difference(threads(), before))
    inputs = windows(File.read!("input.pcm"))
    zero = Nx.broadcast(Nx.tensor(0.0), {2, 1, 128}) |> Nx.backend_transfer(Ortex.Backend)
    hz = Nx.tensor(16_000, type: :s64) |> Nx.backend_transfer(Ortex.Backend)
    parent = self()
    clients = for _ <- 1..@streams, do: spawn_link(fn -> stream(parent, model, hz, zero) end)

    # Warm the session and all streams, then reset each recurrent state for the WAV.
    for input <- Enum.take(inputs, 8), do: round_trip(clients, input)
    Enum.each(clients, &send(&1, {:reset, zero}))

    cpu_start = cpu_us()
    epoch = now()

    rounds =
      inputs
      |> Enum.with_index()
      |> Enum.map(fn {input, index} ->
        due = epoch + index * @period_us
        wait = due - now()
        if wait > 0, do: Process.sleep(div(wait + 999, 1000))
        scores = round_trip(clients, input)
        {now() - due, scores}
      end)

    elapsed = now() - epoch
    cpu_used = cpu_us() - cpu_start
    Enum.each(clients, &send(&1, :stop))
    {latencies, scores} = Enum.unzip(rounds)

    IO.puts(
      Jason.encode!(%{
        mode: mode,
        streams: @streams,
        rounds: length(inputs),
        calls: @streams * length(inputs),
        new_threads: new_threads,
        cpu_us: cpu_used,
        elapsed_us: elapsed,
        p95_us: Enum.at(Enum.sort(latencies), ceil(length(inputs) * 0.95) - 1),
        late_rounds: Enum.count(latencies, &(&1 > @period_us)),
        scores: Base.encode64(IO.iodata_to_binary(scores))
      })
    )
  end

  defp windows(pcm) do
    padded = pcm <> :binary.copy(<<0>>, rem(1024 - rem(byte_size(pcm), 1024), 1024))

    {inputs, _} =
      for(<<frame::binary-size(1024) <- padded>>, do: frame)
      |> Enum.map_reduce(:binary.copy(<<0>>, 128), fn frame, context ->
        audio = context <> frame

        floats =
          for <<n::little-signed-16 <- audio>>, into: <<>>, do: <<n / 32_768::native-float-32>>

        input =
          floats
          |> Nx.from_binary(:f32)
          |> Nx.reshape({1, 576})
          |> Nx.backend_transfer(Ortex.Backend)

        {input, binary_part(frame, 896, 128)}
      end)

    inputs
  end

  defp round_trip(clients, input) do
    Enum.each(clients, &send(&1, {:window, input}))

    for pid <- clients do
      receive do
        {^pid, score} -> score
      after
        30_000 -> raise "stream timed out"
      end
    end
  end

  defp stream(parent, model, hz, state) do
    receive do
      {:window, input} ->
        {score, next} = Ortex.run(model, {input, state, hz})
        send(parent, {self(), Nx.to_binary(score)})
        stream(parent, model, hz, next)

      {:reset, zero} ->
        stream(parent, model, hz, zero)

      :stop ->
        :ok
    end
  end

  defp now, do: System.monotonic_time(:microsecond)
  defp threads, do: MapSet.new(File.ls!("/proc/self/task"))

  defp cpu_us do
    [_, n] = Regex.run(~r/^usage_usec (\d+)$/m, File.read!("/sys/fs/cgroup/cpu.stat"))
    String.to_integer(n)
  end
end

[mode] = System.argv()
SileroBenchmark.run(mode)
