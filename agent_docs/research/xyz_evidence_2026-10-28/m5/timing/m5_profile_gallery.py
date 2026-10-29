import random, uuid, sys
generator=random.Random(20261028)
uuid.uuid4=lambda:uuid.UUID(int=generator.getrandbits(128),version=4)
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from devtools.performance import gallery_crowd as gallery
original = gallery.Measurement.report

def report(self):
    result = original(self)
    if self.profiler is not None:
        self.profiler.create_stats()
        result['precise_profile'] = [dict(file=file, line=line, function=name, calls=cc,
            total_calls=nc, self_ms=tt * 1000, inclusive_ms=ct * 1000)
            for (file, line, name), (cc, nc, tt, ct, callers) in self.profiler.stats.items()]
    return result

gallery.Measurement.report = report
gallery.entry()
