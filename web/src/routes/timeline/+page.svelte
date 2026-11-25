<script>
  import { base } from '$app/paths';
  import { yearTicks } from './year-ticks.js';
  export let data;

  const projects = [
    {
      name: 'Schouwburg Theater (Amsterdam)',
      link: 'https://www.vondel.humanities.uva.nl/onstage/',
      ranges: data.ranges.dutch ? [data.ranges.dutch] : [],
      color: '#EFB119'
    },
    {
      name: 'Comédie-Française (Paris)',
      link: 'https://www.cfregisters.org/#!/',
      ranges: [data.ranges.french],
      color: '#FF725C'
    },
    {
      name: 'Royal Danish Theater (Copenhagen)',
      link: 'https://artex.au.dk/',
      ranges: data.ranges.danish ? [data.ranges.danish] : [],
      color: '#4269D0'
    },
    {
      name: 'Covent Garden (London)',
      link: base + '/london-affiliates',
      ranges: data.ranges.coventGarden ? [data.ranges.coventGarden] : [],
      color: '#4DA011'
    },
    {
      name: 'Drury Lane (London)',
      link: base + '/london-affiliates',
      ranges: data.ranges.druryLane ? [data.ranges.druryLane] : [],
      color: '#DF789A'
    },
    {
      name: 'Teatro de la Cruz (Madrid)',
      link: base + '/madrid-affiliates',
      ranges: [data.ranges.madridCruz],
      color: '#97BBF5'
    },
    {
      name: 'Teatro del Príncipe (Madrid)',
      link: base + '/madrid-affiliates',
      ranges: [data.ranges.madridPrincipe],
      color: '#9C6B4E'
    },
    {
      name: 'Saint-Domingue (All theaters)',
      link: 'https://www.theatreinsaintdomingue.org/',
      ranges: data.ranges.saintDomingue ? [data.ranges.saintDomingue] : [],
      color: '#6BC5B0'
    },
    {
      name: 'New Orleans (All theaters)',
      link: base + '/nola-affiliate',
      ranges: data.ranges.newOrleans ? [data.ranges.newOrleans] : [],
      color: '#A855F7'
    },
  ];

  const allStarts = projects.flatMap(p => p.ranges.map(r => r.start));
  const allEnds = projects.flatMap(p => p.ranges.map(r => r.end));

  const earliestYear = Math.min(...allStarts);
  const latestYear = Math.max(...allEnds);

  const minYear = data.axisOverrides.start ?? Math.floor(earliestYear / 5) * 5;
  const maxYear = data.axisOverrides.end ?? Math.ceil(latestYear / 5) * 5 + 5;
  const yearRange = maxYear - minYear;
  let timelineWidth = 600;
  $: ticks = yearTicks(minYear, maxYear, timelineWidth);
</script>

<svelte:head>
  <title>Data Timeline</title>
</svelte:head>

<main class="timeline-page">
  <!-- HERO SECTION -->
  <section class="hero" style="background-image: url('{base}/images/comparative_over_time_long.png')">
    <div class="hero-overlay">
      <div class="hero-content">
        <h1>Dataset Timelines</h1>
      </div>
    </div>
  </section>

  <section class="timeline-section">
    <p class="intro-text">
      The timelines below indicate the date ranges of the local datasets for each theatrical venue listed.
    </p>

    <div class="timeline-container">
      <div class="year-labels" bind:clientWidth={timelineWidth}>
        {#each ticks as year}
          <div class="year" style="left: {(year - minYear) / yearRange * 100}%">
            {year}
            <div class="vertical-line" style="height: calc(2rem + {projects.length * 50}px);"></div>
          </div>
        {/each}
      </div>

      <div class="lines" style="height: {projects.length * 50}px">
        {#each projects as project, index}
          {@const isExternal = project.link?.startsWith('https://')}
          <div class="label" style="top: {index * 50}px;">
            <a
              href={project.link}
              target={isExternal ? '_blank' : undefined}
              rel={isExternal ? 'noopener noreferrer' : undefined}
            >
              {project.name}{#if project.link} ↗{/if}
            </a>
          </div>
          {#each project.ranges as range}
            <div
              class="line tooltip"
              style="
                background-color: {project.color};
                top: {index * 50 + 20}px;
                left: {(range.start - minYear) / yearRange * 100}%;
                width: {(range.end - range.start) / yearRange * 100}%;
              "
            >
              <span class="tooltip-text">{project.name}: {range.start}–{range.end}</span>
            </div>
          {/each}
        {/each}
      </div>
    </div>
  </section>
</main>

<style>
  main.timeline-page {
    background: #F6F3DE;
    min-height: 100vh;
  }

  /* === HERO FULL-BLEED === */
  .hero {
    position: relative;
    width: 100%;
    height: 45vh;
    background-color: #d6d3d1;
    background-size: cover;
    background-position: center center;
    background-repeat: no-repeat;

    display: flex;
    align-items: center;
    justify-content: center;
  }

  .hero::after {
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 12px;
    background: linear-gradient(
      to bottom,
      rgba(0, 0, 0, 0) 0%,
      #ffffff 100%
    );
    pointer-events: none;
  }

  .hero-overlay {
    width: 100%;
    height: 100%;
    background: linear-gradient(
      rgba(0, 0, 0, 0.45),
      rgba(0, 0, 0, 0.45)
    );
    display: flex;
    align-items: center;
    justify-content: center;
  }

  .hero-content {
    max-width: 900px;
    text-align: center;
    color: white;
    padding: 0 1.5rem;
    position: relative;
  }

  .hero h1 {
    font-size: 2.8rem;
    font-weight: 700;
    margin: 0 0 1rem;
    text-transform: uppercase;
    letter-spacing: 1px;
  }

  .hero p {
    max-width: 720px;
    margin: 0 auto;
    font-size: 1.15rem;
    line-height: 1.6;
  }

  @media (max-width: 700px) {
    .hero {
      height: 50vh;
    }
    .hero h1 {
      font-size: 2rem;
    }
    .hero p {
      font-size: 1rem;
    }
  }

  .timeline-section {
    max-width: 1000px;
    margin: 4rem auto;
    padding: 0 2rem;
  }

  .intro-text {
    font-size: 1.15rem;
    line-height: 1.6;
  }

  .timeline-container {
      position: relative;
      border-top: 2px solid #ccc;
      padding-top: 2rem;
      overflow-x: visible;
  }

  .year-labels {
    position: relative;
    height: 2rem;
    margin-left: 280px;
  }

  .year {
    position: absolute;
    top: -1.5rem;
    transform: translateX(-50%);
    font-size: 0.9rem;
    color: #666;
  }

  .vertical-line {
    position: absolute;
    top: 1.5rem;
    left: 50%;
    transform: translateX(-50%);
    width: 1px;
    background-color: #ccc;
    z-index: -1;
    pointer-events: none;
    opacity: 0.55;
  }

  .lines {
    position: relative;
    margin-top: 2rem;
    margin-left: 280px;
  }

  .line {
    position: absolute;
    height: 10px;
    border-radius: 5px;
    background-color: #999;
    cursor: pointer;
  }

  .tooltip-text {
    visibility: hidden;
    opacity: 0;
    position: absolute;
    background-color: #333;
    color: #fff;
    padding: 6px 10px;
    border-radius: 4px;
    font-size: 0.75rem;
    white-space: nowrap;
    top: -1.8rem;
    left: 50%;
    transform: translateX(-50%);
    z-index: 100;
    transition: opacity 0.2s;
  }

  .line:hover .tooltip-text {
    visibility: visible;
    opacity: 1;
  }

  .label {
    position: absolute;
    right: 100%;
    margin-right: 1rem;
    font-size: 0.9rem;
    color: #333;
    white-space: nowrap;
  }

  .label a {
    text-decoration: none;
    color: #000000;
    font-weight: 500;
  }

  .label a:hover {
    color: rgb(167, 28, 28);
    font-weight: 600;
  }
</style>
