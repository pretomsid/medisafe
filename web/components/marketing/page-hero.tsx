import { Container, Eyebrow } from "./section";

export function PageHero({ eyebrow, icon, title, text }: {
  eyebrow: string; icon?: React.ComponentType<{ className?: string }>; title: React.ReactNode; text: React.ReactNode;
}) {
  return (
    <section className="px-3 pt-2 sm:px-5">
      <div className="mx-auto max-w-[1400px] rounded-[2rem] bg-gradient-to-b from-brand-50 to-white">
        <Container className="py-16 text-center lg:py-20">
          <Eyebrow icon={icon}>{eyebrow}</Eyebrow>
          <h1 className="mx-auto mt-4 max-w-3xl text-4xl font-extrabold leading-tight text-ink sm:text-5xl">{title}</h1>
          <p className="mx-auto mt-5 max-w-2xl text-lg leading-relaxed text-slate-500">{text}</p>
        </Container>
      </div>
    </section>
  );
}
