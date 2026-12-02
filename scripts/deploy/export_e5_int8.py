"""Tạo artifact V5.5 từ E5 ONNX local (chấp nhận bản đã int8); không tải model."""
import argparse
import shutil
from math import prod
from pathlib import Path
from tempfile import TemporaryDirectory

import onnx
from onnx import TensorProto
from onnxruntime.quantization import QuantType, quantize_dynamic

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / 'backend/cloud_models/e5-int8'


def is_int8(path):
    graph = onnx.load(path, load_external_data=False).graph
    largest = max(graph.initializer, key=lambda tensor: prod(tensor.dims))
    return (largest.data_type in (TensorProto.INT8, TensorProto.UINT8)
            and any(node.op_type in ('MatMulInteger', 'QLinearMatMul') for node in graph.node))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'data/models/semantic-e5-small')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    if args.source.resolve() == args.output.resolve():
        parser.error('Đầu ra phải tách khỏi model nguồn.')
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output) as temp:
        output = Path(temp)
        source = args.source / 'model.onnx'
        model = output / 'model.onnx'
        if is_int8(source):
            shutil.copyfile(source, model)
        else:
            quantize_dynamic(source, model, op_types_to_quantize=['MatMul', 'Gather'],
                             weight_type=QuantType.QInt8, per_channel=True)
            if not is_int8(model):
                parser.error('Trọng số chính chưa ở int8; không xuất artifact.')
        shutil.copyfile(args.source / 'tokenizer.json', output / 'tokenizer.json')
        for name in ('model.onnx', 'tokenizer.json'):
            (output / name).replace(args.output / name)
    size = sum((args.output / name).stat().st_size for name in ('model.onnx', 'tokenizer.json'))
    print(f'E5 int8 + tokenizer: {size:,} bytes')


if __name__ == '__main__':
    main()
