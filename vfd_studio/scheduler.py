"""Own each scheduled callback by name and cancel it when its mode stops."""


class Scheduler:
    def __init__(self, root):
        self.root = root
        self.jobs = {}

    def schedule(self, name, delay, callback):
        self.cancel(name)

        def run():
            self.jobs.pop(name, None)
            callback()

        self.jobs[name] = self.root.after(delay, run)

    def cancel(self, name):
        job = self.jobs.pop(name, None)
        if job is not None:
            self.root.after_cancel(job)

    def close(self):
        for name in tuple(self.jobs):
            self.cancel(name)
